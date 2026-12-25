FROM node:24-alpine AS dependencies
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
FROM dependencies AS bundle
RUN npm run build

FROM nginx:alpine AS release
COPY --from=bundle /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 5173

FROM dependencies AS development
EXPOSE 5173
CMD ["npm","run","dev","--","--host","0.0.0.0"]