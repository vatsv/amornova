import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import PlainTextResponse, JSONResponse
from typing import Dict, Any
import urllib.parse
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Импорт конфигурации и клиентов
from app.config import settings
from app.amocrm import AmocrmClient, AmoContact
from app.rnova import RnovaClient
from app.models import PatientData

# Инициализация клиентов
amocrm_client = AmocrmClient(
    access_token=settings.amocrm_access_token,
    subdomain=settings.amocrm_subdomain
)
rnova_client = RnovaClient(
    base_url=settings.renovatio_base_url,
    apikey=settings.renovatio_apikey
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle событие для FastAPI"""
    logger.info("="*50)
    logger.info("Запуск AmoCRM-Renovatio Sync")
    logger.info(f"Pipeline ID: {settings.amocrm_pipeline_id}")
    logger.info(f"Status ID: {settings.amocrm_status_id}")
    logger.info(f"Birthdate Field ID: {settings.amocrm_birthdate_field_id}")
    logger.info(f"Patient ID Field: {settings.amocrm_patient_id_field_id}")
    logger.info("="*50)
    yield
    logger.info("Остановка сервиса")


app = FastAPI(
    title="AmoCRM-Renovatio Sync",
    description="Синхронизация контактов amoCRM с пациентами Renovatio",
    version="1.0.0",
    lifespan=lifespan
)


def extract_patient_from_contact(contact: AmoContact) -> PatientData:
    """
    Извлечь данные пациента из контакта amoCRM
    """
    # Парсим ФИО
    name_parts = contact.name.split() if contact.name else []

    lastname = contact.last_name or (name_parts[0] if len(name_parts) > 0 else "Не указано")
    firstname = contact.first_name or (name_parts[1] if len(name_parts) > 1 else "Не указано")
    thirdname = name_parts[2] if len(name_parts) > 2 else ""

    # Дата рождения из кастомного поля
    birthdate = contact.get_field_value(settings.amocrm_birthdate_field_id)
    if not birthdate:
        birthdate = "01.01.1990"  # Дефолт если не указано
        logger.warning(f"Дата рождения не найдена для контакта {contact.id}, используем дефолт")

    # Пол из кастомного поля (если настроено)
    gender = "1"  # По умолчанию мужской
    if settings.amocrm_gender_field_id:
        gender_value = contact.get_field_value(settings.amocrm_gender_field_id)
        if gender_value:
            gender = gender_value

    return PatientData(
        lastname=lastname,
        firstname=firstname,
        thirdname=thirdname,
        birthdate=birthdate,
        gender=gender,
        mobile=contact.phone,
        email=contact.email
    )


@app.get("/")
async def root():
    """Проверка работоспособности сервиса"""
    return {
        "status": "ok",
        "service": "amocrm-renovatio-sync",
        "version": "1.0.0",
        "settings": {
            "pipeline_id": settings.amocrm_pipeline_id,
            "status_id": settings.amocrm_status_id,
            "birthdate_field": settings.amocrm_birthdate_field_id,
            "patient_field": settings.amocrm_patient_id_field_id
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint для мониторинга"""
    return {"status": "healthy"}


@app.post("/hooks/amocrm/status")
async def webhook_amocrm_status(request: Request):
    """
    Обработка webhook amoCRM при смене статуса сделки

    Триггер: сделка переходит в указанный статус воронки
    Действие: создание/поиск пациента в Renovatio и сохранение ID
    """
    try:
        body = await request.body()
        body_str = body.decode('utf-8')
        logger.info(f"Получен webhook: {body_str[:500]}...")

        # Парсим form-urlencoded данные amoCRM
        parsed = urllib.parse.parse_qs(body_str)

        # Извлекаем изменения сделок
        lead_changes = []
        i = 0
        while f'leads[status][{i}][id]' in parsed:
            lead_changes.append({
                'lead_id': parsed[f'leads[status][{i}][id]'][0],
                'status_id': parsed[f'leads[status][{i}][status_id]'][0],
                'pipeline_id': parsed.get(f'leads[status][{i}][pipeline_id]', [''])[0]
            })
            i += 1

        logger.info(f"Обнаружено {len(lead_changes)} изменений сделок")

        results = []

        for change in lead_changes:
            lead_id = change['lead_id']
            status_id = change['status_id']
            pipeline_id = change['pipeline_id']

            logger.info(f"Сделка {lead_id}: воронка={pipeline_id}, статус={status_id}")

            # Проверяем триггер
            if pipeline_id != settings.amocrm_pipeline_id or status_id != settings.amocrm_status_id:
                logger.debug(f"Сделка {lead_id} - не подходит под триггер, пропуск")
                continue

            logger.info(f"ТРИГГЕР АКТИВИРОВАН для сделки {lead_id}")

            # Получаем контакты сделки
            contacts = await amocrm_client.get_lead_contacts(lead_id)

            if not contacts:
                logger.warning(f"Контакты для сделки {lead_id} не найдены")
                continue

            for contact in contacts:
                try:
                    logger.info(f"Обработка контакта: {contact.name} (ID: {contact.id})")

                    # Извлекаем данные пациента
                    patient = extract_patient_from_contact(contact)
                    logger.info(f"Данные пациента: {patient.model_dump()}")

                    # Создаём/находим пациента в Renovatio
                    rnova_patient = await rnova_client.find_or_create_patient(patient)
                    renovatio_id = rnova_patient.get('patientid')

                    logger.info(f"Renovatio Patient ID: {renovatio_id}")

                    # Сохраняем ID в amoCRM
                    if renovatio_id and settings.amocrm_patient_id_field_id:
                        success = await amocrm_client.update_contact_field(
                            contact.id,
                            settings.amocrm_patient_id_field_id,
                            str(renovatio_id)
                        )
                        logger.info(f"Сохранение ID в amoCRM: {'успех' if success else 'ошибка'}")

                    results.append({
                        'contact_id': contact.id,
                        'renovatio_id': renovatio_id,
                        'status': 'success'
                    })

                except Exception as e:
                    logger.exception(f"Ошибка обработки контакта {contact.id}: {e}")
                    results.append({
                        'contact_id': contact.id,
                        'error': str(e),
                        'status': 'error'
                    })

        logger.info(f"Обработка завершена. Результаты: {results}")
        return PlainTextResponse("OK", status_code=200)

    except Exception as e:
        logger.exception(f"Критическая ошибка webhook: {e}")
        # Возвращаем 200 чтобы amoCRM не повторял запросы
        return PlainTextResponse("ERROR", status_code=200)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )
