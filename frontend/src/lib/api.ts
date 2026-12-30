export type DatabaseStatus = "connected" | "not_configured" | "unavailable";

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  environment: string;
  version: string;
  timestamp: string;
  database: {
    status: DatabaseStatus;
    configured: boolean;
    message: string;
  };
}

export type BusinessRole = "owner" | "admin" | "accountant" | "member" | "viewer";

export interface UserPublic {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  designation: string | null;
  is_active: boolean;
  is_email_verified: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface BusinessSummary {
  id: string;
  name: string;
  legal_name: string | null;
  gstin: string | null;
  currency_code: string;
  role: BusinessRole;
  is_active: boolean;
}

export interface BusinessDetail {
  id: string;
  name: string;
  legal_name: string | null;
  business_type: string | null;
  gstin: string | null;
  pan: string | null;
  state_code: string | null;
  currency_code: string;
  address: string | null;
  city: string | null;
  pincode: string | null;
  email: string | null;
  phone: string | null;
  fiscal_year_start_month: number;
  is_active: boolean;
  role: BusinessRole | null;
  created_at: string;
}

export interface AuthSessionResponse {
  user: UserPublic;
  active_business: BusinessSummary | null;
  businesses: BusinessSummary[];
  access_token?: string | null;
  token_type: string;
  expires_at: string | null;
}

export interface ForgotPasswordResponse {
  message: string;
  email_sent: boolean;
  dev_reset_token: string | null;
}

export interface MessageResponse {
  message: string;
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000"
).replace(/\/+$/, "");

async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      credentials: "include",
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      `Unable to reach the HisabFlow API at ${API_BASE_URL}. Make sure the FastAPI server is running.`,
      0,
      "network_error"
    );
  }

  let payload: unknown = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    payload = await response.json();
  }

  if (!response.ok) {
    let message = `Request failed with HTTP ${response.status}.`;
    let code = `http_${response.status}`;

    if (payload && typeof payload === "object" && "error" in payload) {
      const errObj = (payload as { error?: { message?: string; code?: string; details?: Array<{ msg?: string }> } }).error;
      if (errObj?.code) {
        code = errObj.code;
      }
      if (errObj?.details && errObj.details.length > 0 && errObj.details[0].msg) {
        message = errObj.details[0].msg.replace(/^Value error,\s*/i, "");
      } else if (errObj?.message) {
        message = errObj.message;
      }
    }
    throw new ApiError(message, response.status, code);
  }

  return payload as T;
}

export async function fetchBackendHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health", { method: "GET", signal });
}

export async function apiRegister(input: {
  full_name: string;
  business_name: string;
  email: string;
  password: string;
  phone?: string;
}): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function apiLogin(input: {
  email: string;
  password: string;
}): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function apiLogout(): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/api/v1/auth/logout", {
    method: "POST",
  });
}

export async function apiGetMe(signal?: AbortSignal): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>("/api/v1/auth/me", {
    method: "GET",
    signal,
  });
}

export async function apiUpdateProfile(input: {
  full_name?: string;
  phone?: string | null;
  designation?: string | null;
}): Promise<UserPublic> {
  return apiRequest<UserPublic>("/api/v1/auth/me", {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function apiChangePassword(input: {
  current_password: string;
  new_password: string;
}): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/api/v1/auth/change-password", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function apiForgotPassword(email: string): Promise<ForgotPasswordResponse> {
  return apiRequest<ForgotPasswordResponse>("/api/v1/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function apiResetPassword(input: {
  token: string;
  new_password: string;
}): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/api/v1/auth/reset-password", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function apiSwitchBusiness(businessId: string): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>("/api/v1/auth/switch-business", {
    method: "POST",
    body: JSON.stringify({ business_id: businessId }),
  });
}

export async function apiCreateBusiness(input: {
  name: string;
  gstin?: string;
  city?: string;
}): Promise<BusinessDetail> {
  return apiRequest<BusinessDetail>("/api/v1/businesses", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function apiUpdateBusiness(
  businessId: string,
  input: {
    name?: string;
    legal_name?: string;
    gstin?: string;
    state_code?: string;
    address?: string;
    city?: string;
    pincode?: string;
  }
): Promise<BusinessDetail> {
  return apiRequest<BusinessDetail>(`/api/v1/businesses/${businessId}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

// ---------- Customers ----------

export type InvoiceStatus =
  | "draft"
  | "sent"
  | "partially_paid"
  | "paid"
  | "overdue"
  | "cancelled";

export interface CustomerSummary {
  id: string;
  business_id: string;
  name: string;
  company_name: string | null;
  email: string | null;
  phone: string | null;
  gstin: string | null;
  pan: string | null;
  state_code: string | null;
  billing_address: string | null;
  shipping_address: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  invoice_count: number;
  total_invoiced: string;
  total_paid: string;
  outstanding_balance: string;
}

export interface CustomerInvoiceHistoryItem {
  id: string;
  invoice_number: string;
  status: InvoiceStatus;
  issue_date: string;
  due_date: string | null;
  total_amount: string;
  amount_paid: string;
  balance_due: string;
}

export interface CustomerPaymentHistoryItem {
  id: string;
  invoice_id: string | null;
  direction: "incoming" | "outgoing";
  method: string;
  amount: string;
  payment_date: string;
  reference_number: string | null;
}

export interface CustomerDetail extends CustomerSummary {
  invoices: CustomerInvoiceHistoryItem[];
  payments: CustomerPaymentHistoryItem[];
}

export interface CustomerPayload {
  name: string;
  company_name?: string | null;
  email?: string | null;
  phone?: string | null;
  gstin?: string | null;
  pan?: string | null;
  state_code?: string | null;
  billing_address?: string | null;
  shipping_address?: string | null;
  notes?: string | null;
}

export async function apiListCustomers(
  businessId: string,
  params?: {
    search?: string;
    status?: "active" | "archived" | "all";
    has_gstin?: boolean;
  }
): Promise<CustomerSummary[]> {
  const qs = new URLSearchParams();
  if (params?.search) qs.set("search", params.search);
  if (params?.status) qs.set("status", params.status);
  if (params?.has_gstin !== undefined) qs.set("has_gstin", String(params.has_gstin));
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<CustomerSummary[]>(`/api/v1/businesses/${businessId}/customers${query}`, {
    method: "GET",
  });
}

export async function apiGetCustomer(
  businessId: string,
  customerId: string
): Promise<CustomerDetail> {
  return apiRequest<CustomerDetail>(
    `/api/v1/businesses/${businessId}/customers/${customerId}`,
    { method: "GET" }
  );
}

export async function apiCreateCustomer(
  businessId: string,
  payload: CustomerPayload
): Promise<CustomerSummary> {
  return apiRequest<CustomerSummary>(`/api/v1/businesses/${businessId}/customers`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function apiUpdateCustomer(
  businessId: string,
  customerId: string,
  payload: Partial<CustomerPayload>
): Promise<CustomerSummary> {
  return apiRequest<CustomerSummary>(
    `/api/v1/businesses/${businessId}/customers/${customerId}`,
    { method: "PATCH", body: JSON.stringify(payload) }
  );
}

export async function apiArchiveCustomer(
  businessId: string,
  customerId: string
): Promise<CustomerSummary> {
  return apiRequest<CustomerSummary>(
    `/api/v1/businesses/${businessId}/customers/${customerId}/archive`,
    { method: "POST" }
  );
}

export async function apiRestoreCustomer(
  businessId: string,
  customerId: string
): Promise<CustomerSummary> {
  return apiRequest<CustomerSummary>(
    `/api/v1/businesses/${businessId}/customers/${customerId}/restore`,
    { method: "POST" }
  );
}

// ---------- Invoices ----------

export interface InvoiceItemInput {
  description: string;
  hsn_sac_code?: string | null;
  quantity: string;
  unit_price: string;
  discount_amount: string;
  tax_rate: string;
}

export interface InvoiceItemDetail {
  id: string;
  description: string;
  hsn_sac_code: string | null;
  quantity: string;
  unit_price: string;
  discount_amount: string;
  tax_rate: string;
  tax_amount: string;
  line_total: string;
}

export interface InvoiceListItem {
  id: string;
  business_id: string;
  customer_id: string;
  customer_name: string;
  customer_gstin: string | null;
  invoice_number: string;
  status: InvoiceStatus;
  issue_date: string;
  due_date: string | null;
  currency_code: string;
  subtotal: string;
  discount_amount: string;
  tax_amount: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  total_amount: string;
  amount_paid: string;
  balance_due: string;
  created_at: string;
}

export interface InvoiceAuditEntry {
  id: string;
  action: string;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface InvoiceDetail extends InvoiceListItem {
  place_of_supply: string | null;
  is_inter_state: boolean;
  notes: string | null;
  terms: string | null;
  updated_at: string;
  items: InvoiceItemDetail[];
  customer: {
    id: string;
    name: string;
    company_name: string | null;
    email: string | null;
    phone: string | null;
    gstin: string | null;
    state_code: string | null;
    billing_address: string | null;
  };
  business: {
    id: string;
    name: string;
    legal_name: string | null;
    gstin: string | null;
    state_code: string | null;
    address: string | null;
    city: string | null;
    pincode: string | null;
    email: string | null;
    phone: string | null;
  };
  audit_history: InvoiceAuditEntry[];
}

export interface InvoiceCreatePayload {
  customer_id: string;
  invoice_number?: string | null;
  issue_date: string;
  due_date?: string | null;
  place_of_supply?: string | null;
  discount_amount: string;
  notes?: string | null;
  terms?: string | null;
  status: "draft" | "sent";
  items: InvoiceItemInput[];
}

export async function apiGetNextInvoiceNumber(businessId: string): Promise<string> {
  const res = await apiRequest<{ invoice_number: string }>(
    `/api/v1/businesses/${businessId}/invoices/next-number`,
    { method: "GET" }
  );
  return res.invoice_number;
}

export async function apiListInvoices(
  businessId: string,
  params?: { search?: string; status?: InvoiceStatus | "all"; customer_id?: string }
): Promise<InvoiceListItem[]> {
  const qs = new URLSearchParams();
  if (params?.search) qs.set("search", params.search);
  if (params?.status && params.status !== "all") qs.set("status", params.status);
  if (params?.customer_id) qs.set("customer_id", params.customer_id);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<InvoiceListItem[]>(`/api/v1/businesses/${businessId}/invoices${query}`, {
    method: "GET",
  });
}

export async function apiGetInvoice(
  businessId: string,
  invoiceId: string
): Promise<InvoiceDetail> {
  return apiRequest<InvoiceDetail>(
    `/api/v1/businesses/${businessId}/invoices/${invoiceId}`,
    { method: "GET" }
  );
}

export async function apiCreateInvoice(
  businessId: string,
  payload: InvoiceCreatePayload
): Promise<InvoiceDetail> {
  return apiRequest<InvoiceDetail>(`/api/v1/businesses/${businessId}/invoices`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function apiUpdateInvoice(
  businessId: string,
  invoiceId: string,
  payload: Partial<Omit<InvoiceCreatePayload, "status">>
): Promise<InvoiceDetail> {
  return apiRequest<InvoiceDetail>(
    `/api/v1/businesses/${businessId}/invoices/${invoiceId}`,
    { method: "PATCH", body: JSON.stringify(payload) }
  );
}

export async function apiUpdateInvoiceStatus(
  businessId: string,
  invoiceId: string,
  status: InvoiceStatus
): Promise<InvoiceDetail> {
  return apiRequest<InvoiceDetail>(
    `/api/v1/businesses/${businessId}/invoices/${invoiceId}/status`,
    { method: "POST", body: JSON.stringify({ status }) }
  );
}

export async function apiDeleteInvoice(
  businessId: string,
  invoiceId: string
): Promise<MessageResponse> {
  return apiRequest<MessageResponse>(
    `/api/v1/businesses/${businessId}/invoices/${invoiceId}`,
    { method: "DELETE" }
  );
}

export function getInvoicePdfUrl(
  businessId: string,
  invoiceId: string,
  inline = false
): string {
  return `${API_BASE_URL}/api/v1/businesses/${businessId}/invoices/${invoiceId}/pdf${
    inline ? "?inline=true" : ""
  }`;
}

// ---------- Payments & Statements ----------

export type PaymentMethodType =
  | "cash"
  | "bank_transfer"
  | "upi"
  | "card"
  | "neft"
  | "rtgs"
  | "imps"
  | "cheque"
  | "other";

export interface PaymentRecord {
  id: string;
  business_id: string;
  receipt_number: string | null;
  invoice_id: string | null;
  invoice_number: string | null;
  invoice_status: InvoiceStatus | null;
  invoice_total: string | null;
  invoice_balance_due: string | null;
  customer_id: string | null;
  customer_name: string | null;
  direction: "incoming" | "outgoing";
  method: PaymentMethodType;
  amount: string;
  currency_code: string;
  payment_date: string;
  reference_number: string | null;
  notes: string | null;
  is_voided: boolean;
  voided_at: string | null;
  void_reason: string | null;
  created_at: string;
}

export interface OutstandingInvoice {
  id: string;
  invoice_number: string;
  customer_id: string;
  customer_name: string;
  customer_phone: string | null;
  status: InvoiceStatus;
  issue_date: string;
  due_date: string | null;
  total_amount: string;
  amount_paid: string;
  balance_due: string;
  is_overdue: boolean;
  days_overdue: number;
}

export interface PaymentSummary {
  total_collected: string;
  total_outstanding: string;
  overdue_amount: string;
  overdue_count: number;
  outstanding_count: number;
  payment_count: number;
  outstanding_invoices: OutstandingInvoice[];
  overdue_invoices: OutstandingInvoice[];
}

export interface WhatsAppReminder {
  invoice_id: string;
  invoice_number: string;
  customer_name: string;
  phone_number: string | null;
  balance_due: string;
  is_overdue: boolean;
  message: string;
  whatsapp_url: string | null;
  delivery_status: string;
  disclaimer: string;
}

export async function apiGetPaymentsSummary(businessId: string): Promise<PaymentSummary> {
  return apiRequest<PaymentSummary>(`/api/v1/businesses/${businessId}/payments/summary`, {
    method: "GET",
  });
}

export async function apiListPayments(
  businessId: string,
  params?: {
    search?: string;
    method?: PaymentMethodType | "all";
    invoice_id?: string;
    customer_id?: string;
    from_date?: string;
    to_date?: string;
    include_voided?: boolean;
  }
): Promise<PaymentRecord[]> {
  const qs = new URLSearchParams();
  if (params?.search) qs.set("search", params.search);
  if (params?.method && params.method !== "all") qs.set("method", params.method);
  if (params?.invoice_id) qs.set("invoice_id", params.invoice_id);
  if (params?.customer_id) qs.set("customer_id", params.customer_id);
  if (params?.from_date) qs.set("from_date", params.from_date);
  if (params?.to_date) qs.set("to_date", params.to_date);
  if (params?.include_voided) qs.set("include_voided", "true");
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<PaymentRecord[]>(`/api/v1/businesses/${businessId}/payments${query}`, {
    method: "GET",
  });
}

export async function apiRecordPayment(
  businessId: string,
  payload: {
    invoice_id: string;
    amount: string;
    payment_date: string;
    method: PaymentMethodType;
    reference_number?: string | null;
    notes?: string | null;
    idempotency_key?: string | null;
  }
): Promise<PaymentRecord> {
  return apiRequest<PaymentRecord>(`/api/v1/businesses/${businessId}/payments`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function apiVoidPayment(
  businessId: string,
  paymentId: string,
  reason: string
): Promise<PaymentRecord> {
  return apiRequest<PaymentRecord>(`/api/v1/businesses/${businessId}/payments/${paymentId}/void`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function getPaymentReceiptPdfUrl(
  businessId: string,
  paymentId: string,
  inline = false
): string {
  return `${API_BASE_URL}/api/v1/businesses/${businessId}/payments/${paymentId}/receipt/pdf${
    inline ? "?inline=true" : ""
  }`;
}

export function getCustomerStatementPdfUrl(
  businessId: string,
  customerId: string,
  params?: { from_date?: string; to_date?: string; inline?: boolean }
): string {
  const qs = new URLSearchParams();
  if (params?.from_date) qs.set("from_date", params.from_date);
  if (params?.to_date) qs.set("to_date", params.to_date);
  if (params?.inline) qs.set("inline", "true");
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return `${API_BASE_URL}/api/v1/businesses/${businessId}/customers/${customerId}/statement/pdf${query}`;
}

export async function apiGetWhatsAppReminder(
  businessId: string,
  invoiceId: string
): Promise<WhatsAppReminder> {
  return apiRequest<WhatsAppReminder>(
    `/api/v1/businesses/${businessId}/invoices/${invoiceId}/whatsapp-reminder`,
    { method: "GET" }
  );
}

// ---------- Vendors & Expenses ----------

export interface VendorSummary {
  id: string;
  business_id: string;
  name: string;
  company_name: string | null;
  email: string | null;
  phone: string | null;
  gstin: string | null;
  state_code: string | null;
  address: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
  expense_count: number;
  total_billed: string;
  total_paid: string;
  outstanding_balance: string;
}

export type ExpenseStatusType = "draft" | "recorded" | "approved" | "paid" | "cancelled";

export interface ExpenseReceiptInfo {
  id: string;
  file_name: string;
  content_type: string;
  file_size_bytes: number;
  created_at: string;
}

export interface ExpenseRecord {
  id: string;
  business_id: string;
  expense_number: string | null;
  vendor_id: string | null;
  vendor_name: string | null;
  expense_date: string;
  paid_at: string | null;
  category: string;
  description: string;
  bill_number: string | null;
  currency_code: string;
  amount: string;
  tax_amount: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  total_amount: string;
  is_itc_eligible: boolean;
  is_cogs: boolean;
  payment_method: PaymentMethodType | null;
  status: ExpenseStatusType;
  notes: string | null;
  is_archived: boolean;
  archived_at: string | null;
  archive_reason: string | null;
  receipts: ExpenseReceiptInfo[];
  created_at: string;
  updated_at: string;
}

export interface ExpenseReport {
  total_expenses: string;
  total_tax: string;
  total_itc_eligible: string;
  unpaid_expenses: string;
  paid_expenses: string;
  expense_count: number;
  categories: string[];
  by_category: Array<{
    category: string;
    count: number;
    base_amount: string;
    tax_amount: string;
    total_amount: string;
  }>;
  by_month: Array<{
    month: string;
    count: number;
    base_amount: string;
    tax_amount: string;
    total_amount: string;
  }>;
}

export async function apiListVendors(businessId: string): Promise<VendorSummary[]> {
  return apiRequest<VendorSummary[]>(`/api/v1/businesses/${businessId}/vendors`, { method: "GET" });
}

export async function apiCreateVendor(
  businessId: string,
  payload: { name: string; gstin?: string | null; phone?: string | null; email?: string | null }
): Promise<VendorSummary> {
  return apiRequest<VendorSummary>(`/api/v1/businesses/${businessId}/vendors`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function apiGetExpenseReports(businessId: string): Promise<ExpenseReport> {
  return apiRequest<ExpenseReport>(`/api/v1/businesses/${businessId}/expenses/reports`, {
    method: "GET",
  });
}

export async function apiListExpenses(
  businessId: string,
  params?: {
    search?: string;
    category?: string;
    payment_method?: PaymentMethodType | "all";
    archive_state?: "active" | "archived" | "all";
    from_date?: string;
    to_date?: string;
  }
): Promise<ExpenseRecord[]> {
  const qs = new URLSearchParams();
  if (params?.search) qs.set("search", params.search);
  if (params?.category && params.category !== "all") qs.set("category", params.category);
  if (params?.payment_method && params.payment_method !== "all") {
    qs.set("payment_method", params.payment_method);
  }
  if (params?.archive_state) qs.set("archive_state", params.archive_state);
  if (params?.from_date) qs.set("from_date", params.from_date);
  if (params?.to_date) qs.set("to_date", params.to_date);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<ExpenseRecord[]>(`/api/v1/businesses/${businessId}/expenses${query}`, {
    method: "GET",
  });
}

export async function apiCreateExpense(
  businessId: string,
  payload: {
    expense_date: string;
    category: string;
    description: string;
    vendor_id?: string | null;
    bill_number?: string | null;
    amount: string;
    tax_rate: string;
    is_inter_state: boolean;
    is_itc_eligible: boolean;
    is_cogs: boolean;
    payment_method: PaymentMethodType;
    status: "draft" | "recorded" | "paid";
    notes?: string | null;
  }
): Promise<ExpenseRecord> {
  return apiRequest<ExpenseRecord>(`/api/v1/businesses/${businessId}/expenses`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function apiUpdateExpense(
  businessId: string,
  expenseId: string,
  payload: {
    expense_date?: string;
    category?: string;
    description?: string;
    vendor_id?: string | null;
    bill_number?: string | null;
    amount?: string;
    tax_rate?: string;
    is_inter_state?: boolean;
    is_itc_eligible?: boolean;
    is_cogs?: boolean;
    payment_method?: PaymentMethodType;
    notes?: string | null;
    correction_reason: string;
  }
): Promise<ExpenseRecord> {
  return apiRequest<ExpenseRecord>(`/api/v1/businesses/${businessId}/expenses/${expenseId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function apiMarkExpensePaid(
  businessId: string,
  expenseId: string,
  payload: { paid_at: string; payment_method: PaymentMethodType }
): Promise<ExpenseRecord> {
  return apiRequest<ExpenseRecord>(
    `/api/v1/businesses/${businessId}/expenses/${expenseId}/mark-paid`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export async function apiArchiveExpense(
  businessId: string,
  expenseId: string,
  reason: string
): Promise<ExpenseRecord> {
  return apiRequest<ExpenseRecord>(
    `/api/v1/businesses/${businessId}/expenses/${expenseId}/archive`,
    { method: "POST", body: JSON.stringify({ reason }) }
  );
}

export async function apiUploadExpenseReceipt(
  businessId: string,
  expenseId: string,
  file: File
): Promise<ExpenseReceiptInfo> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(
    `${API_BASE_URL}/api/v1/businesses/${businessId}/expenses/${expenseId}/receipts`,
    {
      method: "POST",
      body: formData,
      credentials: "include",
    }
  );
  if (!response.ok) {
    let msg = `Receipt upload failed (HTTP ${response.status}).`;
    try {
      const data = (await response.json()) as { error?: { message?: string } };
      if (data.error?.message) msg = data.error.message;
    } catch {
      // keep fallback
    }
    throw new ApiError(msg, response.status);
  }
  return (await response.json()) as ExpenseReceiptInfo;
}

export function getExpenseReceiptUrl(
  businessId: string,
  expenseId: string,
  documentId: string
): string {
  return `${API_BASE_URL}/api/v1/businesses/${businessId}/expenses/${expenseId}/receipts/${documentId}`;
}

// ---------- Bookkeeping ----------

export type AccountTypeValue = "asset" | "liability" | "equity" | "revenue" | "expense";

export interface AccountBalance {
  id: string;
  code: string;
  name: string;
  account_type: AccountTypeValue;
  description: string | null;
  is_system: boolean;
  is_active: boolean;
  total_debit: string;
  total_credit: string;
  balance: string;
}

export interface FinancialSummary {
  from_date: string | null;
  to_date: string | null;
  revenue: string;
  cogs: string;
  gross_profit: string;
  operating_expenses: string;
  total_expenses: string;
  net_profit: string;
  monthly_expenses: string;
  trial_balance_debits: string;
  trial_balance_credits: string;
  is_balanced: boolean;
  account_balances: AccountBalance[];
}

export interface JournalEntryRecord {
  id: string;
  entry_number: string;
  entry_date: string;
  description: string;
  status: "draft" | "posted" | "voided";
  source_type: string | null;
  source_id: string | null;
  reverses_entry_id: string | null;
  total_debit: string;
  total_credit: string;
  posted_at: string | null;
  created_at: string;
  lines: Array<{
    id: string;
    account_id: string;
    account_code: string;
    account_name: string;
    account_type: AccountTypeValue;
    description: string | null;
    debit: string;
    credit: string;
  }>;
}

export interface GeneralLedgerRow {
  entry_id: string;
  entry_number: string;
  entry_date: string;
  source_type: string | null;
  account_code: string;
  account_name: string;
  account_type: AccountTypeValue;
  description: string;
  debit: string;
  credit: string;
  running_balance: string;
}

export interface LedgerRecordRow {
  record_id: string;
  record_date: string;
  reference: string;
  party_name: string | null;
  category_or_status: string;
  amount: string;
  tax_amount: string;
  total_amount: string;
  paid_or_balance: string;
}

export interface PartyBalanceRow {
  party_id: string;
  name: string;
  gstin: string | null;
  total_billed: string;
  total_settled: string;
  balance: string;
}

export async function apiGetBookkeepingSummary(
  businessId: string,
  params?: { from_date?: string; to_date?: string }
): Promise<FinancialSummary> {
  const qs = new URLSearchParams();
  if (params?.from_date) qs.set("from_date", params.from_date);
  if (params?.to_date) qs.set("to_date", params.to_date);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<FinancialSummary>(`/api/v1/businesses/${businessId}/bookkeeping/summary${query}`, {
    method: "GET",
  });
}

export async function apiListAccounts(businessId: string): Promise<AccountBalance[]> {
  return apiRequest<AccountBalance[]>(`/api/v1/businesses/${businessId}/bookkeeping/accounts`, {
    method: "GET",
  });
}

export async function apiCreateAccount(
  businessId: string,
  payload: { code: string; name: string; account_type: AccountTypeValue; description?: string }
): Promise<AccountBalance> {
  return apiRequest<AccountBalance>(`/api/v1/businesses/${businessId}/bookkeeping/accounts`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function apiListJournalEntries(businessId: string): Promise<JournalEntryRecord[]> {
  return apiRequest<JournalEntryRecord[]>(
    `/api/v1/businesses/${businessId}/bookkeeping/journal-entries`,
    { method: "GET" }
  );
}

export async function apiCreateJournalEntry(
  businessId: string,
  payload: {
    entry_date: string;
    description: string;
    lines: Array<{ account_id: string; debit: string; credit: string; description?: string }>;
  }
): Promise<JournalEntryRecord> {
  return apiRequest<JournalEntryRecord>(
    `/api/v1/businesses/${businessId}/bookkeeping/journal-entries`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export async function apiReverseJournalEntry(
  businessId: string,
  entryId: string,
  reason: string
): Promise<JournalEntryRecord> {
  return apiRequest<JournalEntryRecord>(
    `/api/v1/businesses/${businessId}/bookkeeping/journal-entries/${entryId}/reverse`,
    { method: "POST", body: JSON.stringify({ reason }) }
  );
}

export async function apiGetGeneralLedger(
  businessId: string,
  params?: { account_id?: string; from_date?: string; to_date?: string }
): Promise<GeneralLedgerRow[]> {
  const qs = new URLSearchParams();
  if (params?.account_id) qs.set("account_id", params.account_id);
  if (params?.from_date) qs.set("from_date", params.from_date);
  if (params?.to_date) qs.set("to_date", params.to_date);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<GeneralLedgerRow[]>(
    `/api/v1/businesses/${businessId}/bookkeeping/general-ledger${query}`,
    { method: "GET" }
  );
}

export async function apiGetSubLedger(
  businessId: string,
  ledgerType: "sales" | "purchases" | "expenses" | "payments"
): Promise<LedgerRecordRow[]> {
  return apiRequest<LedgerRecordRow[]>(
    `/api/v1/businesses/${businessId}/bookkeeping/ledgers/${ledgerType}`,
    { method: "GET" }
  );
}

export async function apiGetCustomerBalances(businessId: string): Promise<PartyBalanceRow[]> {
  return apiRequest<PartyBalanceRow[]>(
    `/api/v1/businesses/${businessId}/bookkeeping/customer-balances`,
    { method: "GET" }
  );
}

export async function apiGetVendorBalances(businessId: string): Promise<PartyBalanceRow[]> {
  return apiRequest<PartyBalanceRow[]>(
    `/api/v1/businesses/${businessId}/bookkeeping/vendor-balances`,
    { method: "GET" }
  );
}
