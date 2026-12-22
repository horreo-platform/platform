{{- define "service.selectorLabels" -}}
service: {{ .Values.name }}
env: {{ .Values.environment }}
{{- end }}

{{- define "service.labels" -}}
{{ include "service.selectorLabels" . }}
owner: {{ .Values.owner | quote }}
{{- end }}
