import express from "express";
import { onReturnReceived } from "../refunds/webhook";
import { createOrder } from "./orders";
import { getQuote } from "./quotes";

export const app = express();

app.use(express.json());
app.post("/orders", createOrder);
app.get("/quotes", getQuote);
app.post("/webhooks/returns", onReturnReceived);
