/**
 * 客户 360 响应字段归一化
 * 对齐 customer_name / contact_person 以及报价、合同历史字段
 */

export function normalizeCustomer360(payload = {}) {
  const data = payload?.data && payload.basic_info === undefined && payload.quotes === undefined
    ? payload.data
    : payload;
  const basic = data.basic_info || data;

  return {
    ...data,
    ...basic,
    customer_name: basic.customer_name || data.customer_name || basic.name || "",
    contact_person: basic.contact_person || data.contact_person || basic.contactPerson || "",
    contact_phone: basic.contact_phone || data.contact_phone || basic.phone || "",
    contact_email: basic.contact_email || data.contact_email || basic.email || "",
    customer_type: basic.customer_type || data.customer_type || basic.type || "",
    customer_level: basic.customer_level || data.customer_level || basic.level || "",
    status: basic.status || data.status || "",
    quotes: Array.isArray(data.quotes) ? data.quotes.map(normalizeQuoteHistoryItem) : [],
    contracts: Array.isArray(data.contracts)
      ? data.contracts.map(normalizeContractHistoryItem)
      : [],
  };
}

export function normalizeQuoteHistoryItem(quote = {}) {
  return {
    ...quote,
    quote_id: quote.quote_id ?? quote.id,
    quote_code: quote.quote_code || quote.id || "",
    total_price: quote.total_price ?? quote.amount ?? 0,
    valid_until: quote.valid_until || quote.validUntil || "",
    status: quote.status || "",
  };
}

export function normalizeContractHistoryItem(contract = {}) {
  return {
    ...contract,
    contract_id: contract.contract_id ?? contract.id,
    contract_code: contract.contract_code || contract.id || "",
    contract_amount: contract.contract_amount ?? contract.amount ?? 0,
    signed_date: contract.signed_date || contract.startDate || "",
    status: contract.status || "",
  };
}
