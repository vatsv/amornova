from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # amoCRM
    amocrm_access_token: str
    amocrm_subdomain: str = "cliniceco"
    amocrm_pipeline_id: str = "3230260"
    amocrm_status_id: str = "33071545"

    # ID кастомных полей amoCRM
    amocrm_birthdate_field_id: int = 289575
    amocrm_gender_field_id: int = 0  # Укажите ID поля пола
    amocrm_patient_id_field_id: int = 0  # Поле для сохранения ID из Renovatio

    # Renovatio
    renovatio_apikey: str
    renovatio_base_url: str = "https://app.rnova.org/api/public"

    # Сервер
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

settings = Settings()
