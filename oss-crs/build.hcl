// Docker Buildx Bake file for `oss-crs prepare`

group "default" {
  targets = ["crs-proxyguard-base"]
}

target "crs-proxyguard-base" {
  dockerfile = "oss-crs/proxyguard.Dockerfile"
  context    = "."
  tags       = ["crs-proxyguard-base:latest"]
}
