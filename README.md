# SmartConnect-p2c1-2026

Proyecto SmartConnect – Asignatura Back End – 2026.

API REST desarrollada con Django y Django REST Framework para administrar personas, terrenos, viviendas y puntos de acceso, y controlar ingresos mediante RFID, aplicación móvil y códigos QR temporales.

## Tecnologías

- Python
- Django 6.1.3
- Django REST Framework
- Django REST Framework Simple JWT
- MySQL
- Git y GitHub

## Requisitos

- Python instalado.
- MySQL Server.
- Git.
- Entorno virtual de Python.

## 1. Clonar el repositorio

```bash
git clone https://github.com/pamelamb0805/SmartConnect-p2c1-2026.git
cd SmartConnect-p2c1-2026
git checkout preavance
```

## 2. Crear y activar el entorno virtual

**Windows / Git Bash:**

```bash
python -m venv venv
source venv/Scripts/activate
```

**Windows / CMD:**

```cmd
python -m venv venv
venv\Scripts\activate
```

**Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
```

## 3. Instalar dependencias

```bash
pip install --upgrade pip
pip install -r requirements.txt
```