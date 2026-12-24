FROM node:24-slim
WORKDIR /web
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build
CMD ["npm","run","dev","--","--host","0.0.0.0","--strictPort"]
