# AGENTS.md — StaySync

## Proyecto
StaySync es una aplicación web dirigida a los hoteles, encargada de gestionar sus reservaciones, habitaciones y locaciones, además de incluir un punto de venta (POS), en este mismo repositorio habrá una carpeta para el frontend y otra para el backend, el código deberá implementar la arquitectura limpia (domain, application, infraestructure y api) además de los principios SOLID

## Tecnologías

### Frontend
- TypeScript
- React con Vite (SPA)
- Vitest + React Testing Library

### Backend
- Python
- FastAPI
- FastAPI Users
- pytest + httpx
- SQLAlchemy
- Alembic

## Comandos
- Ejecutar: `docker compose up --build`

## Frontend
- Tests: `<comando>`
- Lint/formato: `<comando>`

## Estilo y convenciones
- Código en inglés
- Mensajes al usuario en español
- Arquitectura limpia (Domain, Application, Infrastructure, API)
- Principios SOLID en todo el código
- Python 3.14 o superior
- Variables, clases o funciones intuitivas y explicitas
- Reutilizar código

## Reglas
- Planea con Opus y delega las tareas a sub-agentes con sonnet para tareas complejas y haiku para tareas simples
- Trabaja en ramas diferentes por cada funcionalidad en la que trabajes
- Revisar docs/bdarchitecture para conocer la estructura de la base de datos que se necesita para satifacer todas las features

## Al terminar cualquier tarea
- Ejecutar todos los test