from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime
import re

class ContactCustomField(BaseModel):
    field_id: int
    field_name: str = ""
    values: List[Dict[str, Any]] = []

class AmoContact(BaseModel):
    """Модель контакта amoCRM"""
    id: int
    name: str = ""
    first_name: str = ""
    last_name: str = ""
    custom_fields_values: List[Dict[str, Any]] = []

    # Поля для удобного доступа
    phone: str = ""
    email: str = ""
    birthdate: str = ""

class PatientData(BaseModel):
    """Единая модель данных пациента для Renovatio API"""
    lastname: str
    firstname: str
    thirdname: str = ""
    birthdate: str  # Формат: dd.mm.yyyy
    gender: str = "1"  # "1" - мужской, "2" - женский
    mobile: str = ""
    phone: str = ""
    email: str = ""

    @field_validator('birthdate')
    @classmethod
    def validate_birthdate(cls, v):
        """Проверка формата даты dd.mm.yyyy"""
        if not re.match(r'^\d{2}\.\d{2}\.\d{4}$', v):
            raise ValueError('Дата должна быть в формате dd.mm.yyyy')
        return v

    @field_validator('gender')
    @classmethod
    def validate_gender(cls, v):
        """Приведение пола к формату API"""
        v_lower = str(v).lower().strip()
        if v_lower in ['1', 'м', 'male', 'муж', 'мужской']:
            return "1"
        elif v_lower in ['2', 'ж', 'female', 'жен', 'женский']:
            return "2"
        return "1"  # По умолчанию

    @field_validator('mobile')
    @classmethod
    def normalize_phone(cls, v):
        """Нормализация телефона: оставляем только цифры, формат 7XXXXXXXXXX"""
        if not v:
            return ""
        digits = re.sub(r'\D', '', v)
        if digits.startswith('8') and len(digits) == 11:
            digits = '7' + digits[1:]
        elif len(digits) == 10:
            digits = '7' + digits
        return digits

class RnovaPatient(BaseModel):
    """Модель созданного пациента из Renovatio"""
    patientid: int
    lastname: str = ""
    firstname: str = ""
    thirdname: str = ""
    birthdate: str = ""
    mobile: str = ""
    email: str = ""