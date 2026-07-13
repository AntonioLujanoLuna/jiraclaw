# Single-node Vault for the self-hosted Compose deployment. Its API has no host
# port mapping and is reachable only over the Docker backend network.
ui = true
disable_mlock = false

storage "raft" {
  path    = "/vault/file"
  node_id = "jiraclaw-vault-1"
}

listener "tcp" {
  address     = "0.0.0.0:8200"
  cluster_address = "0.0.0.0:8201"
  tls_disable = 1
}

api_addr     = "http://vault:8200"
cluster_addr = "http://vault:8201"
