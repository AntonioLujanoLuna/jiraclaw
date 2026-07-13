# JiraClaw stores one Jira PAT per user at secret/users/<user-id>/jira.
# This policy intentionally grants no access outside that prefix.
path "secret/data/users/*" {
  capabilities = ["create", "read", "update", "delete"]
}

path "secret/metadata/users/*" {
  capabilities = ["read", "list", "delete"]
}
