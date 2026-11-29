#!/bin/sh
# Dashboard en vivo (MQTT) y grabador CSV UPM MotoStudent Petrol.
# Instala lo que falte (solo la primera vez) y abre el programa.
exec python3 "$(dirname "$0")/lanzador.py" dashboard "$@"
