{{- define "microservice.labels" -}}
app: {{ .Values.name }}
app.kubernetes.io/name: {{ .Values.name }}
{{- if .Values.versionLabel }}
app.kubernetes.io/version: {{ .Values.versionLabel | quote }}
{{- end }}
app.kubernetes.io/part-of: retail-store
{{- end }}
