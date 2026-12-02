{{/* Environment variable that reads one key from the outlift-secrets Secret. */}}
{{- define "outlift.secretEnv" -}}
- name: {{ .name }}
  valueFrom:
    secretKeyRef:
      name: {{ .root.Values.secretName }}
      key: {{ .key }}
{{- end -}}
