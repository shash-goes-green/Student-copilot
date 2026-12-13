FROM node:22-slim
WORKDIR /app
COPY package.json ./
RUN npm install
COPY app ./app
COPY tsconfig.json health*.mjs ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm test && npm run build && chown -R node:node .next
USER node
CMD ["npm", "start"]
