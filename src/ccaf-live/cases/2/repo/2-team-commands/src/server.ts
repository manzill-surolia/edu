import express from "express";
import { loans } from "./api/loans";
import { reminders } from "./api/reminders";
import { reservations } from "./api/reservations";

const app = express();
app.use(express.json());
app.use("/api/loans", loans);
app.use("/api/reminders", reminders);
app.use("/api/reservations", reservations);
app.listen(3000);
