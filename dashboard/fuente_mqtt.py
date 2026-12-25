"""Fuente de datos MQTT. Esconde paho-mqtt detrás de dos señales de Qt.

paho trabaja en su propio hilo; las señales de Qt llevan cada mensaje al hilo de la ventana de forma
segura, así que ya no hace falta una cola ni variables globales compartidas entre hilos.
"""
from __future__ import annotations

import json
import time
from datetime import datetime

import paho.mqtt.client as mqtt
from PyQt6 import QtCore


def aplanar(datos: dict) -> dict:
    """Convierte ENG_DIAG:[1,2,3,4] en ENG_DIAG_0..ENG_DIAG_3."""
    plano = {}
    for k, v in datos.items():
        if isinstance(v, list):
            plano.update({f"{k}_{i}": x for i, x in enumerate(v)})
        else:
            plano[k] = v
    return plano


def latencia_total(hora_moto: int, llegada: datetime) -> int:
    """Milisegundos entre la toma de datos en la moto y la llegada al PC (los dos relojes, en la misma zona horaria).

    Puede salir negativa si los relojes no están bien puestos en hora: no se corrige, para que se note.
    """
    hora_pc = (llegada.hour * 3600 + llegada.minute * 60 + llegada.second) * 1000 + llegada.microsecond // 1000
    return (hora_pc - hora_moto + 43_200_000) % 86_400_000 - 43_200_000  # ±12 h: válido también al pasar la medianoche


class FuenteMQTT(QtCore.QObject):
    datoRecibido = QtCore.pyqtSignal(float, object)  # (segundos desde el primer mensaje, fila)
    estadoConexion = QtCore.pyqtSignal(object)       # None = conectado; (título, detalle) = problema

    def __init__(self, broker: str, puerto: int, topic: str, usuario=None, password=None, tls=False):
        super().__init__()
        self._broker, self._puerto, self._topic = broker, puerto, topic
        self._t0: float | None = None
        self._error = None
        self._cerrando = False
        self._cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if usuario:
            self._cliente.username_pw_set(usuario, password)
        if tls:
            self._cliente.tls_set()
        self._cliente.on_connect = self._al_conectar
        self._cliente.on_connect_fail = self._al_fallar
        self._cliente.on_disconnect = self._al_desconectar
        self._cliente.on_message = self._al_recibir
        self._cliente.reconnect_delay_set(min_delay=1, max_delay=10)

    @property
    def destino(self) -> str:
        return f"{self._broker}:{self._puerto}"

    def iniciar(self) -> None:
        """Conecta sin bloquear (aunque no haya internet) y reintenta solo en un hilo aparte."""
        self._cliente.connect_async(self._broker, self._puerto, keepalive=60)
        self._cliente.loop_start()

    def detener(self) -> None:
        self._cerrando = True
        self._cliente.disconnect()
        self._cliente.loop_stop()

    def _avisar(self, error) -> None:
        if error != self._error:  # Solo avisa cuando cambia
            self._error = error
            self.estadoConexion.emit(error)

    # ----- Callbacks de paho (hilo MQTT) -----
    def _al_conectar(self, client, userdata, flags, reason_code, properties):
        print(f"Conectado al broker (código: {reason_code})")
        if reason_code.is_failure:
            self._avisar(("CONEXIÓN RECHAZADA", f"El servidor MQTT ha rechazado la conexión ({reason_code}). Revisa USUARIO y PASSWORD."))
            return
        self._avisar(None)
        client.subscribe(self._topic)  # Aquí, para que se repita en cada reconexión

    def _al_fallar(self, client, userdata):
        if self._error is None:
            print(f"Sin conexión con el broker {self.destino}. Se seguirá intentando...")
        if self._error is None or self._error[0] != "CONEXIÓN PERDIDA":  # Si se perdió estando conectados, se mantiene ese aviso
            self._avisar(("SIN CONEXIÓN", f"No se puede conectar con el servidor MQTT ({self.destino}). "
                                          "Comprueba que el ordenador tiene conexión a internet. Reintentando automáticamente..."))

    def _al_desconectar(self, client, userdata, disconnect_flags, reason_code, properties):
        if not self._cerrando:
            print("Conexión con el broker perdida. Se seguirá intentando...")
            self._avisar(("CONEXIÓN PERDIDA", "Se ha perdido la conexión con el servidor MQTT. "
                                              "Comprueba la conexión a internet. Reintentando automáticamente..."))

    def _al_recibir(self, client, userdata, msg):
        llegada = datetime.now()  # Lo primero: hora de llegada, antes de procesar nada
        try:
            datos = json.loads(msg.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            print(f"Payload no válido en {msg.topic}")
            return
        if not isinstance(datos, dict):
            print(f"Payload sin variables en {msg.topic}")
            return
        fila = aplanar(datos)
        fila["t_rx"] = llegada.isoformat(timespec="milliseconds")  # Hora de recepción en el PC
        hora = fila.pop("HORA", 0)  # Hora del día en la moto al tomar los datos [ms]; 0 = sin sincronizar
        if hora:
            fila["LAT_TOTAL"] = latencia_total(hora, llegada)
        ahora = time.monotonic()
        if self._t0 is None:
            self._t0 = ahora
        self.datoRecibido.emit(ahora - self._t0, fila)
