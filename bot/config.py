# -*- coding: utf-8 -*-
"""Конфигурация бота."""
import os

TOKEN = os.environ.get("BOT_TOKEN", "")

# ID владельцев, которым разрешено рассылка / управление (через запятую)
OWNER_IDS = {int(x) for x in os.environ.get("OWNER_IDS", "").split(",") if x.strip().isdigit()}

# Времена автоматической публикации (часы, локальный часовой пояс сервера)
PUBLISH_HOURS = [7, 13, 20]

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "..", "motivo.db"))
OUTPUT_DIR = os.environ.get("OUTPUT_DIR", os.path.join(os.path.dirname(__file__), "..", "output"))

os.makedirs(OUTPUT_DIR, exist_ok=True)
