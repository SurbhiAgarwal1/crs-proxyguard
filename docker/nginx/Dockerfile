ARG NGINX_VERSION=1.27-alpine
FROM nginx:${NGINX_VERSION}

# Replace default nginx configuration with isolated local HTTP/2 (h2c) test config
COPY nginx.conf /etc/nginx/nginx.conf

EXPOSE 8080 8081

CMD ["nginx", "-g", "daemon off;"]
