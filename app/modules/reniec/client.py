import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv("RENIEC_API_URL")
API_TOKEN = os.getenv("RENIEC_API_TOKEN")


def consultar_api_reniec(dni: str):
    if not API_URL or not API_TOKEN:
        return {"error": "La consulta de DNI no está disponible. Contacta al administrador."}

    try:
        headers = {
            "Authorization": f"Bearer {API_TOKEN}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        body = {"dni": dni}

        response = requests.post(API_URL, json=body, headers=headers, timeout=10)

        try:
            data = response.json()
        except Exception:
            return {"error": "No pudimos leer los datos de RENIEC. Inténtalo más tarde."}

        if response.status_code != 200:
            return {
                "error": data.get("message", "No pudimos consultar RENIEC. Inténtalo más tarde."),
                "status_code": response.status_code
            }

        if not data.get("success") or not data.get("data"):
            return {"error": data.get("message", "No encontramos datos para ese DNI. Revisa el número.")}

        persona = data.get("data", {})

        return {
            "dni": persona.get("numero", ""),
            "nombres": persona.get("nombres", ""),
            "apellido_paterno": persona.get("apellido_paterno", ""),
            "apellido_materno": persona.get("apellido_materno", ""),
        }

    except requests.exceptions.Timeout:
        return {"error": "RENIEC tardó en responder. Inténtalo más tarde."}

    except requests.exceptions.RequestException as e:
        return {"error": "No pudimos conectar con RENIEC. Inténtalo más tarde.", "detalle": str(e)}

    except Exception as e:
        return {"error": "No pudimos conectar con RENIEC. Inténtalo más tarde.", "detalle": str(e)}