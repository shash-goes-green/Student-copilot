FROM node:22-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY app ./app
COPY tsconfig.json health*.mjs profile.test.mjs report.test.mjs ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm test && npm run build && chown -R node:node .next
USER node
CMD ["npm", "start"]
