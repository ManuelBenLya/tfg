import sys
from pathlib import Path

# Las pruebas importan agente.py y el paquete smi_agente desde la carpeta del agente
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
