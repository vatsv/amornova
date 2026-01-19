import httpx
from typing import List, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

class AmoContact:
    """Класс для работы с контактом amoCRM"""

    def __init__(self, data: Dict[str, Any]):
        self.id = str(data.get('id', ''))
        self.name = data.get('name', '')
        self.first_name = data.get('first_name', '')
        self.last_name = data.get('last_name', '')
        self.custom_fields_values = data.get('custom_fields_values') or []

        # Извлекаем телефон и email из _embedded
        self.phone = ""
        self.email = ""

        embedded = data.get('_embedded', {})
        phones = embedded.get('phones', [])
        emails = embedded.get('emails', [])

        if phones:
            self.phone = phones[0].get('number', '')
        if emails:
            self.email = emails[0].get('email', '') or emails[0].get('text', '')

        # Также проверяем custom_fields_values на телефон/email
        for field in self.custom_fields_values:
            field_code = field.get('field_code', '')
            values = field.get('values', [])
            if not values:
                continue

            if field_code == 'PHONE' and not self.phone:
                self.phone = values[0].get('value', '')
            elif field_code == 'EMAIL' and not self.email:
                self.email = values[0].get('value', '')

    def get_field_value(self, field_id: int) -> Optional[str]:
        """Получить значение кастомного поля по ID"""
        for field in self.custom_fields_values:
            if field.get('field_id') == field_id:
                values = field.get('values', [])
                if values:
                    return str(values[0].get('value', ''))
        return None


class AmocrmClient:
    """Клиент для работы с API amoCRM"""

    def __init__(self, access_token: str, subdomain: str = "cliniceco"):
        self.access_token = access_token
        self.base_url = f"https://{subdomain}.amocrm.ru/api/v4"
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

    async def get_lead_contacts(self, lead_id: str) -> List[AmoContact]:
        """Получить контакты по ID сделки"""
        async with httpx.AsyncClient(timeout=30) as client:
            try:
                # Получаем сделку с контактами
                resp = await client.get(
                    f"{self.base_url}/leads/{lead_id}",
                    headers=self.headers,
                    params={"with": "contacts"}
                )

                if resp.status_code != 200:
                    logger.error(f"Ошибка API amoCRM {resp.status_code}: {resp.text[:200]}")
                    return []

                lead = resp.json()
                contacts_data = lead.get('_embedded', {}).get('contacts', [])

                if not contacts_data:
                    logger.warning(f"Нет контактов в сделке {lead_id}")
                    return []

                # Загружаем полные данные контактов
                contact_ids = [str(c['id']) for c in contacts_data]
                resp_contacts = await client.get(
                    f"{self.base_url}/contacts",
                    headers=self.headers,
                    params={"id[]": contact_ids}
                )

                if resp_contacts.status_code == 200:
                    contacts = resp_contacts.json().get('_embedded', {}).get('contacts', [])
                    logger.info(f"Загружено {len(contacts)} контактов для сделки {lead_id}")
                    return [AmoContact(c) for c in contacts]

                return []

            except Exception as e:
                logger.exception(f"Ошибка получения контактов: {e}")
                return []

    async def update_contact_field(self, contact_id: str, field_id: int, value: str) -> bool:
        """Обновить кастомное поле контакта"""
        async with httpx.AsyncClient(timeout=30) as client:
            try:
                resp = await client.patch(
                    f"{self.base_url}/contacts/{contact_id}",
                    headers=self.headers,
                    json={
                        "custom_fields_values": [{
                            "field_id": field_id,
                            "values": [{"value": str(value)}]
                        }]
                    }
                )

                if resp.status_code == 200:
                    logger.info(f"Поле {field_id} контакта {contact_id} обновлено на {value}")
                    return True
                else:
                    logger.error(f"Ошибка обновления поля: {resp.status_code} - {resp.text}")
                    return False

            except Exception as e:
                logger.exception(f"Ошибка обновления контакта: {e}")
                return False
