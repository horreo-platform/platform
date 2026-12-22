# Spec: Horreo, una plataforma interna para desarrolladores

- **Estado:** borrador para revisar, 22 de diciembre de 2026
- **Autor:** Marcos Argüelles Rivera

## 1. Qué es

Una plataforma que permite a un desarrollador crear un servicio nuevo rellenando un formulario. Al terminar tiene un repositorio con código de partida, CI/CD, despliegue en Kubernetes, métricas, logs y alertas. No necesita saber Kubernetes ni pedir nada a otro equipo.

El problema que resuelve: sin plataforma, cada equipo copia pipelines y manifiestos de otro proyecto, y cada copia envejece por su cuenta. Aquí el pipeline y el chart de despliegue viven en un solo sitio y todos los servicios los usan.

### Objetivos

| Objetivo | Cómo se mide |
|---|---|
| Alta rápida | Del formulario a una URL en `dev` en menos de 10 minutos |
| Plataforma reproducible | `task up` levanta todo desde cero en menos de 15 minutos |
| Despliegue sin acceso al clúster | Ningún pipeline tiene credenciales de Kubernetes |
| Cabe en un portátil de 16 GB | El clúster usa 6 GB o menos en reposo |
| Fallos visibles | Un fallo provocado genera una alerta en menos de 5 minutos |

Son objetivos, no resultados. El README solo publicará cifras medidas.

### Fuera de alcance en la v1

- Portal web (Backstage u otro)
- Bases de datos bajo demanda
- Varios clústeres, alta disponibilidad y service mesh
- Usuarios y permisos por equipo
- Despliegue permanente en la nube
- El proyecto de agentes, que irá en otro repositorio (ver sección 11)

## 2. Cómo se usa

### Crear un servicio

1. El desarrollador abre **Actions → New service** en el repositorio `platform`.
2. Rellena nombre (`payments-api`), plantilla (`node-api`), responsable y descripción.
3. El workflow valida los datos y crea el repositorio `ORG/payments-api` a partir de la plantilla.
4. El primer pipeline prueba el código, construye la imagen, la escanea y la publica.
5. El workflow registra el servicio en `platform/services/payments-api.yaml`.
6. Argo CD detecta el registro y despliega en `dev`.
7. El resumen del workflow muestra los enlaces al repositorio, a la aplicación y al dashboard.

### Publicar un cambio

1. Abre un PR en su repositorio. Se ejecutan los tests y el escaneo.
2. Al fusionarlo, el pipeline publica la imagen y actualiza la versión de `dev`.
3. Argo CD aplica el cambio.

### Pasar a producción

1. Ejecuta el workflow **Promote**, que abre un PR con la versión que está en `dev`.
2. Revisa y fusiona el PR.
3. Argo CD despliega en `prod` exactamente la misma imagen. No se recompila nada.

### Volver atrás

Revierte el commit de despliegue. Argo CD restaura la versión anterior.

## 3. Arquitectura

```mermaid
flowchart LR
  dev([Desarrollador]) -->|formulario| ns[Workflow New service]

  subgraph GitHub
    ns -->|crea desde plantilla| svc[Repo del servicio]
    ns -->|registra| reg[platform/services]
    svc -->|usa| ci[CI reutilizable]
    ci -->|publica imagen| ghcr[(GHCR)]
    ci -->|actualiza versión| dep[Rama deploy del servicio]
  end

  subgraph k3d [Clúster k3d en el portátil]
    argo[Argo CD] -->|sincroniza| nsdev[Namespaces dev y prod]
    nsdev --> prom[Prometheus]
    nsdev --> alloy[Alloy] --> loki[Loki]
    prom --> graf[Grafana]
    loki --> graf
    prom --> am[Alertmanager]
  end

  argo -.->|lee| reg
  argo -.->|lee| dep
  nsdev -.->|descarga| ghcr
```

La conexión va siempre **del clúster hacia GitHub**. GitHub no puede entrar en un portátil, y tampoco le hace falta: Argo CD consulta los repositorios y aplica lo que encuentra.

### Repositorios

| Repositorio | Contenido |
|---|---|
| `ORG/platform` | Infraestructura, chart, workflows reutilizables, registro de servicios y documentación |
| `ORG/template-node-api` | Plantilla de servicio |
| `ORG/<servicio>` | Uno por servicio, creado por la plataforma |

Se usa una organización gratuita de GitHub porque permite instalar una GitHub App limitada a ella y separa los servicios de prueba del perfil personal. Los repositorios serán públicos.

La organización es `horreo-platform`. En este documento, `ORG` se refiere a ella.

### Estructura de `platform`

```text
platform/
├── CLAUDE.md
├── README.md                    # En inglés
├── Taskfile.yml                 # up, down, status, test, urls, doctor
├── versions.yaml                # Versiones fijadas de todo
├── cluster/k3d.yaml
├── infra/                       # OpenTofu: instala Argo CD y la app raíz
├── gitops/                      # Chart que renderiza la app raíz (app of apps)
│   ├── values.yaml              # Interruptor de monitorización y registro permitido
│   ├── templates/               # ApplicationSet de los servicios y políticas
│   └── platform/                # Monitorización, logs y políticas
├── charts/service/              # Chart común a todos los servicios
├── services/                    # Un YAML por servicio registrado
├── .github/workflows/
│   ├── new-service.yml          # Formulario de alta
│   ├── service-ci.yml           # Reutilizable
│   ├── service-promote.yml      # Reutilizable
│   └── platform-ci.yml          # Pruebas de la propia plataforma
├── tests/
└── docs/
    ├── SPEC.md
    ├── adr/
    ├── runbooks/
    └── postmortems/
```

## 4. Componentes y decisiones

Cada decisión de esta tabla tendrá un ADR breve en inglés en `docs/adr/`.

| Área | Elección | Motivo | Alternativa descartada |
|---|---|---|---|
| Clúster | k3d | Ligero y se crea en segundos sobre Docker Desktop | kind, minikube |
| Infraestructura | OpenTofu | Instala Argo CD de forma declarativa y servirá para Azure | Scripts con Helm |
| Despliegue | Argo CD | GitOps e interfaz visual, útil para la demo | Flux |
| Alta de servicios | Workflow con formulario | No añade nada que mantener | Backstage: pesado para esta fase |
| Empaquetado | Un chart de Helm común | Una mejora llega a todos los servicios | Un chart por servicio |
| Registro de imágenes | GHCR | Integrado con GitHub | Docker Hub |
| Entrada HTTP | Traefik | Ya viene con k3s | Otro controlador |
| Métricas | kube-prometheus-stack | Estándar, incluye alertas y Grafana | Stack a mano |
| Logs | Loki en modo monolítico y Alloy | Bajo consumo | Elastic |
| Políticas | Pod Security `restricted` y ValidatingAdmissionPolicy | Nativos de Kubernetes, sin pods extra | Kyverno: más completo, pero consume memoria |
| Tareas | Taskfile | Funciona igual en Windows y Linux | Make |

**Quién crea el clúster:** el clúster lo crea k3d desde `cluster/k3d.yaml` y OpenTofu instala lo que va dentro. Así no se depende de un provider de la comunidad para k3d. En una versión para Azure, OpenTofu sí crearía el clúster.

### Avisos sobre versiones (comprobados el 22/12/2026)

- **Argo CD:** la rama más reciente es la 3.6. Solo reciben parches las tres últimas versiones menores.
- **Loki:** el chart de código abierto está ahora en `grafana-community/helm-charts`. Usar `deploymentMode: Monolithic`; `SingleBinary` está obsoleto. Desactivar las cachés, el canary y el gateway si no hacen falta.
- **Promtail:** sustituido por Alloy.
- **Trivy:** en marzo de 2026 se comprometieron casi todas las etiquetas de `trivy-action`. Todas las acciones se fijan por SHA completo, nunca por etiqueta.

Las versiones exactas se eligen en la fase 0, consultando la documentación oficial, y se guardan en `versions.yaml`. GitHub Actions y OpenTofu obligan a repetir algunas en sus propios archivos: un test falla si no coinciden.

## 5. Contratos

### Registro de un servicio

`services/payments-api.yaml`:

```yaml
name: payments-api
owner: marcosarguellesrivera
description: Payments API
template: node-api
repoURL: https://github.com/ORG/payments-api
```

Reglas del nombre: minúsculas, números y guiones; empieza por letra; entre 3 y 30 caracteres; no puede existir ya ni empezar por `template-` ni ser `platform`.

### Repositorio de un servicio

- **`main`:** código, tests, `Dockerfile` y un workflow corto que llama a `service-ci.yml`.
- **`deploy`:** solo `values-dev.yaml` y `values-prod.yaml`. Es lo que lee Argo CD.

La rama `deploy` separa la configuración del código. Así el pipeline puede actualizar la versión con el token propio del repositorio, sin permisos sobre ningún otro ni commits automáticos en `main`.

```yaml
# deploy/values-dev.yaml
image:
  repository: ghcr.io/ORG/payments-api
  digest: sha256:...
replicas: 1
env:
  LOG_LEVEL: debug
```

Las imágenes se referencian por **digest**, no por etiqueta, para garantizar que `prod` recibe lo mismo que se probó en `dev`.

### Qué debe cumplir una aplicación

- Escucha en el puerto `8080`
- `GET /healthz` responde si el proceso está vivo
- `GET /readyz` responde si puede recibir tráfico
- `GET /metrics` en formato Prometheus, con `http_requests_total` y `http_request_duration_seconds`
- Logs en JSON por la salida estándar
- Se cierra de forma ordenada al recibir `SIGTERM`
- Se ejecuta sin root

Etiquetas de métricas: `method`, `route` y `status`. `route` es la ruta definida (`/users/:id`), nunca la URL real, para no disparar el número de series.

### Qué genera el chart

Deployment, Service, Ingress, ServiceAccount, NetworkPolicy, ServiceMonitor, reglas de alerta y dashboard. Todos los recursos llevan las etiquetas `service`, `env` y `owner`.

El ServiceMonitor, las reglas de alerta y el dashboard solo se generan con `monitoring.enabled: true`. Sin Prometheus Operator el clúster no conoce esos tipos y Argo CD no podría sincronizar. El valor baja desde un único sitio: `task up` → OpenTofu → app raíz → `gitops` → chart.

### Despliegue con Argo CD

Un `ApplicationSet` combina los archivos de `services/*.yaml` con los entornos `dev` y `prod`. Cada aplicación usa dos fuentes: el chart de `platform` y los valores de la rama `deploy` del servicio.

- **Namespaces:** `<servicio>-dev` y `<servicio>-prod`
- **URLs:** `http://<servicio>.dev.localhost:8080` y `http://<servicio>.prod.localhost:8080`
- **Sincronización:** automática, con `prune`, `selfHeal` y `allowEmpty`. Sin `allowEmpty`, Argo CD se niega a borrar todos los recursos y no se podría revertir la primera promoción
- **`prod` sin promocionar:** si `values-prod.yaml` no tiene digest, el chart no genera ningún recurso
- **Consulta a Git:** cada 60 segundos, tanto en Argo CD (`timeout.reconciliation`, sin jitter) como en el generador del `ApplicationSet` (`requeueAfterSeconds`)

## 6. Pipeline de un servicio

| Paso | En PR | En `main` | Si falla |
|---|---|---|---|
| Lint y tests | Sí | Sí | Se detiene |
| Construir imagen | Sí | Sí | Se detiene |
| Escanear con Trivy | Sí | Sí | Se detiene con vulnerabilidades críticas que tengan arreglo |
| Generar SBOM | No | Sí | Se detiene |
| Publicar en GHCR | No | Sí | Se detiene |
| Actualizar `values-dev.yaml` | No | Sí | Reintenta si otro commit se adelantó |

El escaneo va antes de publicar, para que una imagen rechazada no llegue al registro. Se construye y escanea en un job sin permisos de escritura, y otro publica ese mismo archivo. Un grupo de concurrencia por rama hace que las ejecuciones de `main` esperen su turno: así un commit antiguo no puede desplegarse encima de uno nuevo.

Los servicios llaman a los workflows de `platform` con `@main` y no por SHA. Es una excepción a propósito: una mejora del pipeline tiene que llegar a todos.

## 7. Seguridad

- **GitHub App propia** para el alta de servicios, instalada solo en `ORG` y con los permisos mínimos. Su clave se guarda únicamente en `platform`, en un environment restringido a `main`.
- **Permiso de creación:** usar `repository_creation: write`, disponible desde octubre de 2026, en lugar de `administration: write`. Comprobar en la fase 4 qué permisos adicionales exige crear desde una plantilla que incluye workflows.
- **Pipelines de servicios:** solo `GITHUB_TOKEN`, con `permissions` declarados por job. La organización debe permitir que Actions cree PR para que funcione **Promote**, y los checks de esas PR esperan a que alguien con permiso de escritura los apruebe.
- **Registro de servicios:** el alta escribe en `main` de `platform`. Si esa rama exige PR, la GitHub App necesita una excepción limitada a ella.
- **Entradas del formulario:** se validan y se pasan como variables de entorno. Nunca se insertan directamente en un script.
- **Políticas del clúster**, aplicadas a los namespaces de servicios:
  - Imágenes solo de `ghcr.io/ORG/` y con digest
  - Límites de CPU y memoria obligatorios
  - Sin root y sin contenedores privilegiados (nivel `restricted` de Pod Security)
  - Sistema de archivos en solo lectura
- **Secretos:** ninguno en Git. En la v1 solo existen los de la plataforma, que `task up` lee de un `.env` ignorado por Git.
- **Red:** cada namespace solo acepta tráfico de Traefik y de Prometheus.

## 8. Observabilidad

### SLO de cada servicio

- **Disponibilidad:** 99,5 % de las peticiones sin error 5xx en 30 días
- **Latencia:** 95 % de las peticiones por debajo de 300 ms

El clúster local no está siempre encendido, así que el dato a 30 días no será representativo. La demo usará ventanas cortas y el README lo dirá.

### Alertas

| Alerta | Condición | Gravedad |
|---|---|---|
| `HighErrorBudgetBurn` | El presupuesto de error se consume demasiado rápido en una ventana corta y otra larga | Crítica |
| `HighLatency` | p95 por encima de 300 ms durante 5 minutos | Aviso |
| `ServiceDown` | Ninguna réplica disponible durante 2 minutos | Crítica |
| `CrashLooping` | Reinicios repetidos | Aviso |

Cada alerta incluye las etiquetas `service`, `env` y `owner`, y una anotación `runbook_url`. Si hay poco tráfico, las alertas basadas en porcentajes no deben saltar por un solo error.

### Dashboards

- **Servicio:** peticiones, errores, latencia, saturación, presupuesto de error, versión desplegada y logs
- **Plataforma:** servicios registrados, estado de sincronización y consumo del clúster

## 9. Recursos

El equipo tiene 16 GB de RAM y Docker Desktop. Presupuesto orientativo, que se medirá en cada fase:

| Componente | Memoria |
|---|---|
| k3s (1 servidor, sin agentes) | 1,0 GB |
| Argo CD, sin Dex ni notificaciones | 0,8 GB |
| Prometheus, Alertmanager y operador | 1,2 GB |
| Grafana | 0,3 GB |
| Loki y Alloy | 0,6 GB |
| 3 servicios en `dev` y `prod` | 0,6 GB |
| **Total estimado** | **4,5 GB** |

- Dar 8 GB a WSL2 en `.wslconfig` (`memory=8GB`).
- Retención de 24 horas en Prometheus y Loki.
- `task up PROFILE=minimal` levanta el clúster sin monitorización. Es el único perfil hasta la fase 3, que añade `full` y lo deja por defecto.
- Si se superan los 6 GB, se quita Loki antes que las métricas.

## 10. Plan por fases

Cada fase termina con algo que funciona, su documentación y un PR. No se empieza la siguiente sin cumplir los criterios.

### Fase 0: preparación

**A mano:**
1. Elegir nombre y crear la organización gratuita en GitHub.
2. Crear el repositorio público `platform`.
3. Instalar `k3d`, `kubectl`, `helm`, `tofu`, `task` y `gh`.
4. Ajustar la memoria de WSL2.

**Con Claude Code:** estructura de carpetas, `versions.yaml`, `Taskfile.yml`, `platform-ci.yml` y plantilla de ADR.

**Criterios:**
- [ ] `task doctor` comprueba las herramientas y dice cómo instalar la que falte
- [ ] El CI valida YAML, OpenTofu y workflows

### Fase 1: clúster y GitOps

**Se construye:** clúster k3d, OpenTofu con Argo CD, app raíz y chart `service` básico. Se prueba con un servicio de ejemplo y una imagen pública; las políticas llegan en la fase 2. El CI crea un k3d temporal en cada PR y ejecuta los criterios; el tiempo y la memoria se miden en el portátil.

**Criterios:**
- [ ] `task up` funciona desde cero y también si se ejecuta dos veces seguidas
- [ ] `task down` lo borra todo
- [ ] Un cambio en Git llega al clúster sin usar `kubectl`
- [ ] Si se borra un Deployment a mano, Argo CD lo restaura
- [ ] Queda medido el tiempo de arranque y la memoria

### Fase 2: camino completo de un servicio

**Se construye:** `template-node-api` (TypeScript), `service-ci.yml`, `service-promote.yml`, `ApplicationSet` y políticas. El primer servicio se crea a mano desde la plantilla.

**Criterios:**
- [ ] Un merge en `main` llega a `dev` sin intervención
- [ ] La promoción a `prod` usa el mismo digest
- [ ] Revertir el commit de despliegue restaura la versión anterior
- [ ] Una imagen con una vulnerabilidad crítica conocida no se publica
- [ ] El clúster rechaza un pod sin límites o de otro registro
- [ ] El k3d temporal del CI comprueba también las políticas

**Al terminar, el proyecto ya puede aparecer en el README del perfil.**

### Fase 3: observabilidad

**Se construye:** Prometheus, Grafana, Loki, Alloy, dashboards, alertas, runbooks, generador de carga con k6 y la cuenta de solo lectura de la sección 11. La plantilla añade una variable `FAULT_RATE`, desactivada por defecto, para provocar errores.

**Criterios:**
- [ ] Un servicio nuevo tiene dashboard y alertas sin configurar nada
- [ ] Al activar `FAULT_RATE`, salta la alerta en menos de 5 minutos
- [ ] Desde la alerta se llega al runbook y a los logs
- [ ] Hay un postmortem de un fallo provocado, indicado como simulado
- [ ] El consumo sigue por debajo de 6 GB

### Fase 4: autoservicio

**Se construye:** GitHub App, `new-service.yml`, workflow de baja y documentación para desarrolladores.

**Orden del alta:** validar, crear el repositorio, esperar al primer pipeline y registrar. El registro va al final para que Argo CD nunca intente desplegar una imagen que no existe.

**Rama `deploy`:** GitHub solo copia la rama principal de una plantilla, salvo con `include_all_branches`. El alta crea esa rama con el nombre de imagen del servicio nuevo.

**Criterios:**
- [ ] Del formulario a una URL en menos de 10 minutos
- [ ] Un nombre inválido o repetido falla antes de crear nada
- [ ] Si falla a mitad, se puede repetir y continúa donde se quedó
- [ ] La baja retira el servicio del clúster y archiva el repositorio, sin borrarlo
- [ ] Alguien que no conoce el proyecto crea un servicio siguiendo solo la guía

### Fase 5: presentación

- [ ] README en inglés: problema, diagrama, demo, decisiones, límites y resultados medidos
- [ ] Vídeo de 2 minutos: crear un servicio, desplegarlo, romperlo y recuperarlo
- [ ] ADR completos
- [ ] Proyecto añadido al perfil

### Opcional

- Despliegue temporal en Azure con OpenTofu, borrándolo al terminar para no generar gasto
- Segunda plantilla en otro lenguaje
- Firma de imágenes con Cosign
- Canary con Argo Rollouts

## 11. Preparado para el proyecto de agentes

El siguiente proyecto investigará las alertas de esta plataforma. Para facilitarlo, la v1 deja listos:

- Alertas con `service`, `env`, `owner` y `runbook_url`
- Runbooks con estructura fija: síntoma, comprobaciones, causas y solución
- Historial de despliegues en Git, útil para relacionar un fallo con un cambio
- Una cuenta de solo lectura en el clúster
- Fallos reproducibles, que servirán para medir a los agentes

## 12. Riesgos

| Riesgo | Respuesta |
|---|---|
| Falta memoria | Perfil `minimal`, retención corta y medición en cada fase |
| Las imágenes de GHCR se crean como privadas | Confirmado en la fase 2. Solo se puede cambiar desde la web, una vez por servicio. La fase 4 debe avisar de ese paso o usar un `imagePullSecret` |
| El primer pipeline no arranca al crear el repositorio desde la plantilla | En la fase 2 arrancó solo al crearlo con un usuario. Falta comprobarlo con la GitHub App en la fase 4 |
| El primer pipeline termina antes de que exista la rama `deploy` | El alta crea la rama nada más crear el repositorio |
| `*.localhost` no resuelve en alguna herramienta | Usar `curl --resolve` o el archivo `hosts` |
| El alcance crece | Lo que no esté en la fase actual va a un issue |
| Parece un montaje de herramientas sin criterio | ADR, pruebas, cifras medidas y límites explicados |

## 13. Decisiones pendientes

1. ~~Nombre del proyecto y de la organización~~: Horreo y `horreo-platform`
2. Canal de las alertas: solo Alertmanager, Telegram o Discord. Propuesta: empezar solo con Alertmanager
3. ~~Lenguaje de la plantilla~~: TypeScript
