import httpx
from typing import Dict, Any, Optional
import logging
from app.models import PatientData

logger = logging.getLogger(__name__)


class RnovaClient:
    """Клиент для работы с API Renovatio (МИС)"""

    def __init__(self, base_url: str, apikey: str):
        self.base_url = base_url.rstrip('/')
        self.apikey = apikey

    async def create_patient(self, patient: PatientData) -> Dict[str, Any]:
        """
        Создать пациента в Renovatio

        API endpoint: POST /createPatient
        Content-Type: application/x-www-form-urlencoded

        Обязательные поля: lastname, firstname, birthdate (dd.mm.yyyy), gender (1/2)
        """
        async with httpx.AsyncClient(timeout=30) as client:
            url = f"{self.base_url}/createPatient"

            # Формируем данные для form-urlencoded
            data = {
                'apikey': self.apikey,
                'lastname': patient.lastname,
                'firstname': patient.firstname,
                'thirdname': patient.thirdname or '',
                'birthdate': patient.birthdate,
                'gender': patient.gender,
                'mobile': patient.mobile or '',
                'phone': patient.phone or '',
                'email': patient.email or ''
            }

            logger.info(f"Создание пациента: {patient.lastname} {patient.firstname}")
            logger.debug(f"POST {url} | Data: {data}")

            response = await client.post(
                url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

            result = response.json()
            logger.debug(f"Ответ Renovatio: {result}")

            if result.get('error') == 0:
                patient_data = result.get('data', {})
                patient_id = patient_data.get('patientid')
                logger.info(f"Пациент создан успешно! ID: {patient_id}")
                return patient_data
            else:
                error_desc = result.get('data', {}).get('desc', 'Неизвестная ошибка')
                error_code = result.get('data', {}).get('code', '')
                logger.error(f"Ошибка Renovatio [{error_code}]: {error_desc}")
                raise ValueError(f"Renovatio error: {error_desc}")

    async def get_patient(self, patient_id: Optional[int] = None, 
                          mobile: Optional[str] = None,
                          lastname: Optional[str] = None,
                          firstname: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Поиск пациента в Renovatio

        API endpoint: POST /getPatient
        """
        async with httpx.AsyncClient(timeout=30) as client:
            url = f"{self.base_url}/getPatient"

            data = {'apikey': self.apikey}

            if patient_id:
                data['id'] = patient_id
            if mobile:
                data['mobile'] = mobile
            if lastname:
                data['lastname'] = lastname
            if firstname:
                data['firstname'] = firstname

            response = await client.post(
                url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

            result = response.json()

            if result.get('error') == 0:
                patients = result.get('data', [])
                if patients:
                    return patients[0] if isinstance(patients, list) else patients

            return None

    async def find_or_create_patient(self, patient: PatientData) -> Dict[str, Any]:
        """
        Найти существующего пациента или создать нового
        Поиск по телефону для избежания дубликатов
        """
        # Сначала ищем по телефону
        if patient.mobile:
            existing = await self.get_patient(mobile=patient.mobile)
            if existing:
                logger.info(f"Найден существующий пациент ID: {existing.get('patientid')}")
                return existing

        # Если не найден - создаём
        return await self.create_patient(patient)