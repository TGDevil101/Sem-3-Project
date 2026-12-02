"""MySQL connection settings used only by the Python EDA workflow."""

import os

import mysql.connector


def get_db_connection():
    """Open one connection using environment variables or local defaults."""
    settings = {
        "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
        "database": os.getenv("MYSQL_DATABASE", "sudoku_project"),
        "connection_timeout": 5,
    }
    return mysql.connector.connect(**settings)
