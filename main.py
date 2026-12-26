#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Точка входа мотивационного Telegram-бота MOTIVO.

Запуск:
    export BOT_TOKEN="123456:ABC..."
    python main.py
"""
import logging

from bot.handlers import build_app

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)

if __name__ == "__main__":
    app = build_app()
    print("🚀 MOTIVO запущен. Остановка — Ctrl+C")
    app.run_polling(allowed_updates=None)
