# Frontend container for FinancoLead — dev server mode for simplicity
FROM node:20-alpine

WORKDIR /app

# Install deps first (cache-friendly)
COPY frontend/package.json frontend/yarn.lock* ./
RUN yarn install --frozen-lockfile 2>/dev/null || yarn install

# App code
COPY frontend/ ./

# React dev server (react-scripts). Warnings-as-errors OFF for smoother DX.
ENV CI=false
ENV WATCHPACK_POLLING=true

EXPOSE 3000
CMD ["yarn", "start"]
