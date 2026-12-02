# Lista de Comprobación — Grabación Demo Day

> Duración máxima: **150 segundos**. Objetivo del guion: **142 s**. Este documento no implica que el video ya esté grabado.

---

## 1. Preparación del entorno

- [ ] Estoy en `C:\Users\leon5\Downloads\IA\Proyecto`.
- [ ] La carpeta `knowledge/` contiene las 15 guías y `results/` sigue intacta.
- [ ] El entorno virtual `.venv` existe y responde.
- [ ] Cierro correo, Slack, notificaciones y pestañas personales.
- [ ] Oculto la barra de marcadores y dejo el zoom del navegador al 100–110 %.
- [ ] Tengo el guion en otra pantalla o impreso.
- [ ] Tengo cronómetro visible (celular o reloj) y micrófono probado.

## 2. Comprobación de Ollama y del modelo

```powershell
ollama list
ollama ps
```

- [ ] `ollama list` muestra `qwen2.5:0.5b`.
- [ ] Tras una consulta, `ollama ps` muestra `qwen2.5:0.5b` con `100% GPU`.
- [ ] No hay otro modelo pesado consumiendo VRAM.

## 3. Inicio de Streamlit

```powershell
.\.venv\Scripts\streamlit.exe run app.py --client.toolbarMode=minimal
```

- [ ] Abre `http://localhost:8501`.
- [ ] La barra lateral muestra `Ollama conectado · qwen2.5:0.5b listo (GPU)`.
- [ ] La barra lateral muestra `Base documental: 15 guías oficiales (30 fragmentos indexados con BM25 + MiniLM CPU)`.
- [ ] No se ve la barra *Deploy* de Streamlit.
- [ ] Veo las tres pestañas: **🔍 Diagnosticar error**, **🧭 Arquitectura LangGraph y Base RAG**, **📊 Evaluación y Limitaciones**.

## 4. Calentamiento del modelo

- [ ] Cargo el Escenario 1 y pulso **🚀 Diagnosticar error**.
- [ ] Espero la primera respuesta (puede tardar 20–30 s).
- [ ] Confirmo que la siguiente consulta tarda 7–12 s.
- [ ] Pulso **🧹 Limpiar**.

## 5. Las tres consultas exactas

### Escenario 1 · Node.js (consulta corta)

```
Al iniciar mi servidor Node.js me aparece en consola:
Error: listen EADDRINUSE: address already in use :::3000
```

> No uses el texto exacto del selector: añade `[NPM-02]` como documento complementario y puede omitir `netstat`/`lsof`.

### Escenario 2 · Prisma (consulta corta)

```
Error: P1001: Can't reach database server at `localhost`:`5432`
```

### Escenario 3 · Django / Python (texto del selector)

```
En mi proyecto con Python y Django me aparece django.db.utils.OperationalError: no such table: auth_user al iniciar el servidor.
```

## 6. Comprobación de resultados esperados

### Escenario 1

- [ ] **Tecnología identificada: Node.js**.
- [ ] Recupera **`[NODE-01]`**.
- [ ] BM25 ≈ 82 y similitud ≈ 0,86.
- [ ] **Fidelidad verificada**.
- [ ] **Cómo comprobarlo** muestra `netstat -ano | findstr :3000` y `lsof -i :3000`.

### Escenario 2

- [ ] **Tecnología identificada: Prisma**.
- [ ] Recupera **`[PRISMA-01]`**.
- [ ] Muestra puntajes **BM25**, **semántico** y **RRF**.
- [ ] **Evidencia suficiente** y **Fidelidad verificada**.
- [ ] Menciona PostgreSQL, el puerto en `.env` y `Get-Service *postgres*` / `sudo systemctl status postgresql`.
- [ ] El desplegable **🔬 Inspeccionar compuertas de fidelidad, candidatos RAG y traza LangGraph** muestra la traza de nodos.

### Escenario 3

- [ ] **Tecnología identificada: Fuera de alcance**.
- [ ] **Recuperación documental: Insuficiente ⚠️**.
- [ ] **Abstención segura 🛡️** en menos de 0,1 s.
- [ ] No inventa causas ni comandos.
- [ ] La traza incluye `abstenerse_sin_evidencia`.
- [ ] No queda visible la tarjeta de una fuente anterior (si ocurre, pulsar **🧹 Limpiar**).

## 7. Orden de las pestañas

1. **🔍 Diagnosticar error** — presentación, problema y los tres escenarios.
2. **🧭 Arquitectura LangGraph y Base RAG** — solo durante la sección de arquitectura (`0:30–0:52`).
3. **📊 Evaluación y Limitaciones** — solo al final (`1:52–2:12`).

## 8. Controles de audio, pantalla y cronómetro

- [ ] Prueba de 10 s de audio y video.
- [ ] Micrófono claro, sin eco ni ruido de fondo.
- [ ] Resolución estable y texto legible.
- [ ] El cronómetro está visible pero fuera del encuadre.
- [ ] Hablo mientras hago clic; no espero en silencio al modelo.
- [ ] Pulso **🧹 Limpiar** entre escenarios.
- [ ] Abro el desplegable solo en los Escenarios 2 y 3.

## 9. Verificación de duración máxima

- [ ] El guion tiene ~298 palabras y una duración objetivo de **142 s**.
- [ ] Ensayo cronometrado completo por debajo de **150 s**.
- [ ] Si me paso, recorto primero la sección de evaluación, no la demostración.
- [ ] El video final dura **≤ 150 s**.

## 10. Verificación del enlace del video

- [ ] Subo el video como “no listado” o con permiso de visualización.
- [ ] Abro el enlace en una ventana de incógnito.
- [ ] Confirmo que el evaluador puede verlo sin iniciar sesión.
- [ ] Pego el enlace en `docs/technical_sheet.md`, campo **Enlace al video**.
- [ ] El enlace no caduca antes de la fecha de entrega.

## 11. Confirmación de las tres evidencias de entrega

- [ ] **Video** de máximo 150 s, individual y accesible.
- [ ] **Ficha técnica** (`docs/technical_sheet.md`) con el enlace del video pegado.
- [ ] **Desarrollo técnico** (`Proyecto/`) accesible para el evaluador.

## 12. Qué evitar mostrar

- [ ] No mostrar `.env`, tokens, contraseñas ni datos personales.
- [ ] No mostrar tablas crudas de evaluación.
- [ ] No expandir el historial de la sesión.
- [ ] No mostrar la barra *Deploy*.
- [ ] No mostrar una corrida con **No verificada** en el Escenario 2.
- [ ] No afirmar “100 % de fidelidad”: son métricas automáticas históricas del conjunto reservado.
