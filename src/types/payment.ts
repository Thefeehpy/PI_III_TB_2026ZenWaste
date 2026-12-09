import type { Anuncio, MaterialNegociado } from "@/types/anuncio";

export type PaymentMethod = "credit" | "debit" | "pix";
export type OrderStatus =
  "awaiting_payment" | "pending" | "paid" | "failed" | "canceled" | "expired";

export interface BuyerDetails {
  name: string;
  email: string;
  document: string;
  phone: string;
}

export interface PixPayment {
  id: string;
  copyPaste: string;
  expiresAt: string;
}

export interface PaymentOrder {
  id: string;
  number: string;
  createdAt: string;
  paidAt?: string;
  item: MaterialNegociado;
  quantity: number;
  /** Monetary amounts are always integer BRL cents. The backend must calculate them again. */
  totalCents: number;
  buyer: BuyerDetails;
  fulfillment: "pickup" | "quote";
  pickup?: { date: string; status: "pending" | "approved" | "rejected"; version: number; rejectionReason: string; respondedAt: string | null };
  reservationExpiresAt?: string;
  shipping?: {
    freightId: string; status: "aguardando_carga" | "cotando" | "aguardando_pagamento" | "contratado" | "cancelado";
    materialCents: number; freightCents: number; origin: string; destination: string; loadConditions: string;
    expiresAt: string; selectedQuoteId: string | null; payoutStatus: string;
    suggestedFreightCents?: number | null;
    publicQuote?: boolean;
    loadRejectionReason?: string;
    quotes: { id: string; carrier: string; amountCents: number; days: number; conditions: string; version?: number; awaitingCarrier?: boolean }[];
    pickupAt: string | null; carrierDeliveredAt: string | null; received: boolean;
    mtr: { draftId?: string; status: string; number: string | null; documentAvailable: boolean; receiptStatus?: string };
  };
  status: OrderStatus;
  method?: PaymentMethod | "checkout";
  installments: number;
  card?: { brand: string; last4: string };
  pix?: PixPayment;
}

export interface CreateOrderInput {
  fulfillment?: "pickup" | "quote";
  destination?: string;
  pickupDate?: string;
  freightBudget?: string;
  carrierIds?: number[];
  listing: Anuncio;
  quantity: number;
  buyer: BuyerDetails;
  /** Reuse this key when retrying a request after an uncertain response. */
  idempotencyKey: string;
}

export interface CardPaymentInput {
  method: "credit" | "debit";
  token: string;
  brand: string;
  last4: string;
  installments: number;
  idempotencyKey: string;
}

/** Replace the demo implementation with an authenticated HTTP adapter. Never send PAN/CVV here. */
export interface PaymentService {
  mode: "demo" | "live";
  createOrder(input: CreateOrderInput): Promise<PaymentOrder>;
  getOrder(id: string): Promise<PaymentOrder>;
  listOrders(): Promise<PaymentOrder[]>;
  payWithCard(id: string, input: CardPaymentInput): Promise<PaymentOrder>;
  createPix(id: string, idempotencyKey: string): Promise<PaymentOrder>;
  cancelOrder(id: string): Promise<PaymentOrder>;
  simulateResult?: (
    id: string,
    result: "paid" | "failed",
  ) => Promise<PaymentOrder>;
}
