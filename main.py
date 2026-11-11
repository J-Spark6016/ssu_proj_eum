"""Enzonic이 감지하는 Flask 배포 진입점."""
from flask import Flask

from app import configure_app

app = Flask("app", static_folder=None)
configure_app(app)
