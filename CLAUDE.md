# Horreo

Plataforma interna para desarrolladores sobre Kubernetes local. La spec completa está en `docs/SPEC.md`. Léela antes de empezar una fase.

## Forma de trabajar

- Trabaja solo en la fase indicada. Lo demás se apunta como issue.
- Antes de escribir código, propón un plan breve y espera el visto bueno.
- Si la spec es ambigua o resulta equivocada, dilo y propón el cambio. No la contradigas en silencio.
- Avanza en pasos pequeños que se puedan probar. Explica el porqué de cada pieza de Kubernetes: el autor tiene que poder defenderla en una entrevista.
- Una fase está terminada cuando se han ejecutado sus criterios de aceptación y se muestra el resultado. No marques nada que no hayas comprobado.
- No publiques cifras inventadas ni estimadas como si fueran medidas.

## Entorno

- Windows con Docker Desktop (WSL2) y 16 GB de RAM. El clúster debe usar 6 GB o menos.
- Las tareas se lanzan con `task`. No uses Make.
- Archivos con finales de línea LF, forzados en `.gitattributes`.
- Antes de cualquier `kubectl`, `helm` o `tofu`, comprueba que el contexto es el clúster k3d de este proyecto.

## Reglas técnicas

- Consulta la documentación oficial antes de elegir versiones o valores de un chart. No te fíes de la memoria.
- Fija todas las versiones en `versions.yaml`. Nada de `latest`.
- GitHub Actions: fija cada acción por SHA completo con la versión en un comentario, declara `permissions` mínimos por job y no insertes entradas de usuario en `run`.
- Los cambios en el clúster van por Git y Argo CD. `kubectl` es solo para consultar y depurar.
- Todo contenedor tiene requests, límites, probes y usuario sin root.
- Ningún secreto en Git.

## Git

- Una rama por tarea y PR hacia `main`.
- Commits en inglés y en imperativo: `Add service chart`.
- El único autor es `marcosarguellesrivera`. Comprueba `git config user.name` y `user.email` antes del primer commit.
- No añadas `Co-Authored-By` ni ninguna atribución a Claude en commits o PR.
- Pide confirmación antes de crear o borrar repositorios, o de hacer cualquier cosa que cueste dinero.

## Idioma

- Código, commits, README, ADR y runbooks: inglés.
- Conversación y `docs/SPEC.md`: español.

