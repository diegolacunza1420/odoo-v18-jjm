export function isFiscalPrinterConfigured(config) {
    return config.company_id.country_id.code === "IT" && config.it_fiscal_printer_ip;
}

export function isFiscalPrinterActive(config) {
    return isFiscalPrinterConfigured(config) && config.it_fiscal_printer_ip !== "0.0.0.0";
}

export function formatRefundInfo(zRepNumber, receiptNumber, receiptDate, serialNumber) {
    const pad = (number) => number && String(number).padStart(4, "0");
    // The printer expects "REFUND zzzz nnnn ddmmyyyy serial", one space between fields.
    return ["REFUND", pad(zRepNumber), pad(receiptNumber), receiptDate, serialNumber]
        .filter(Boolean)
        .join(" ");
}
