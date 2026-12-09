FROM node:26-alpine
WORKDIR /app

# Keep the Alpine userspace patched at image-build time.
RUN apk upgrade --no-cache

COPY package*.json ./
RUN if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi

COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
