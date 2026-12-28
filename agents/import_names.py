"""
Import names that differ from the PyPI distribution that provides them.

Every entry in VERIFIED was checked against PyPI: the distribution exists, and
its published wheel contains the import name. Names that only differ by case,
"-" or "_" are left out, because PyPI already treats those as the same.

Checking the mapped name matters even when the import name also exists on
PyPI: that can be an unrelated or squatted project.

The much longer list in pipreqs_mapping.txt comes from the pipreqs project
(Apache 2.0, see THIRD_PARTY_NOTICES.md). For those we only checked that the
distribution exists, so VERIFIED wins where the two disagree.
"""

from pathlib import Path

VERIFIED = {
    "Crypto": "pycryptodome",
    "Cryptodome": "pycryptodomex",
    "MySQLdb": "mysqlclient",
    "OpenGL": "PyOpenGL",
    "OpenSSL": "pyOpenSSL",
    "PIL": "Pillow",
    "Xlib": "python-xlib",
    "attr": "attrs",
    "bs4": "beautifulsoup4",
    "bson": "pymongo",
    "corsheaders": "django-cors-headers",
    "cv2": "opencv-python",
    "dateutil": "python-dateutil",
    "decouple": "python-decouple",
    "discord": "discord.py",
    "dns": "dnspython",
    "docx": "python-docx",
    "dotenv": "python-dotenv",
    "engineio": "python-engineio",
    "environ": "django-environ",
    "faiss": "faiss-cpu",
    "fitz": "PyMuPDF",
    "git": "GitPython",
    "github": "PyGithub",
    "gridfs": "pymongo",
    "grpc": "grpcio",
    "jose": "python-jose",
    "jwt": "PyJWT",
    "kafka": "kafka-python",
    "magic": "python-magic",
    "mpl_toolkits": "matplotlib",
    "multipart": "python-multipart",
    "nacl": "PyNaCl",
    "pptx": "python-pptx",
    "psycopg2": "psycopg2-binary",
    "pywintypes": "pywin32",
    "rest_framework": "djangorestframework",
    "ruamel": "ruamel.yaml",
    "serial": "pyserial",
    "skimage": "scikit-image",
    "sklearn": "scikit-learn",
    "slugify": "python-slugify",
    "socketio": "python-socketio",
    "speech_recognition": "SpeechRecognition",
    "tabula": "tabula-py",
    "telegram": "python-telegram-bot",
    "umap": "umap-learn",
    "usb": "pyusb",
    "websocket": "websocket-client",
    "win32api": "pywin32",
    "wx": "wxPython",
    "yaml": "PyYAML",
    "zmq": "pyzmq",
}


def _load_pipreqs() -> dict:
    lines = Path(__file__).with_name("pipreqs_mapping.txt").read_text().splitlines()
    return dict(line.split(":", 1) for line in lines if line and not line.startswith("#"))


IMPORT_TO_PYPI = {**_load_pipreqs(), **VERIFIED}
