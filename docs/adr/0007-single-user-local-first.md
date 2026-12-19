# ADR-0007: Single-user, local-first y privacidad

- **Estado**: Aceptada
- **Fecha**: 2026-12-19

## Contexto

El sistema maneja datos personales (CV, salario pretendido, historial de postulaciones) y el repositorio es público.

## Decisión

Aplicación de un único usuario, sin autenticación en el MVP, con todos los puertos publicados sólo en `127.0.0.1`. Datos personales sólo en el volumen de PostgreSQL y en `data/private/` (gitignored). El repo contiene exclusivamente datos ficticios. Secretos por variables de entorno. Envío a servicios externos deshabilitado por defecto, con redacción opcional de PII.

## Alternativas evaluadas

- **Multiusuario con auth desde el inicio**: más valor de portfolio, pero retrasa el núcleo de negocio sin necesidad real.

## Consecuencias

+ Foco en el dominio; superficie de ataque mínima.
- Desplegar fuera de localhost requiere agregar autenticación (E14).
