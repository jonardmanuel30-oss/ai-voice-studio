export default function PricingModal({ isOpen, usage, onClose }) {
  if (!isOpen) return null;

  const checkoutUrl = usage?.checkout_url || null;
  const isPro = usage?.plan === "pro";

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="pricing-modal-title"
      onClick={onClose}
    >
      <div className="card modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="card-header">
          <div>
            <h2 id="pricing-modal-title" className="card-title" style={{ fontSize: "1.25rem" }}>
              Upgrade AI Voice Studio
            </h2>
            <p className="history-subtitle">
              Simple, transparent pricing — no hidden API fees
            </p>
          </div>
          <button
            type="button"
            className="secondary-btn"
            onClick={onClose}
            aria-label="Close pricing dialog"
          >
            Close
          </button>
        </div>

        <div className="pricing-grid">
          <div className="pricing-tier">
            <div className="pricing-tier-name">Free</div>
            <div className="pricing-amount">
              $0 <span>/ month</span>
            </div>
            <ul className="pricing-features">
              <li>3,000 characters per day</li>
              <li>All 41 voices across 7 languages</li>
              <li>Voice previews &amp; speed control</li>
              <li>WAV downloads &amp; private history</li>
            </ul>
            <button type="button" className="secondary-btn" disabled style={{ width: "100%" }}>
              {isPro ? "Included" : "Current Plan"}
            </button>
          </div>

          <div className="pricing-tier featured">
            <div className="pricing-tier-top">
              <span className="pricing-tier-name">Pro</span>
              <span className="plan-badge pro">POPULAR</span>
            </div>
            <div className="pricing-amount">
              $5 <span>/ month</span>
            </div>
            <ul className="pricing-features">
              <li>100,000 characters per day</li>
              <li>Full Multi-Speaker Dialogue scripts</li>
              <li>Long-form scripts up to 25,000 chars</li>
              <li>Commercial use rights (Apache-2.0)</li>
            </ul>

            {isPro ? (
              <button type="button" className="primary-btn" disabled>
                Active Pro Plan
              </button>
            ) : checkoutUrl ? (
              <a
                className="primary-btn"
                style={{ textDecoration: "none" }}
                href={checkoutUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                Upgrade to Pro — $5/mo
              </a>
            ) : (
              <button type="button" className="primary-btn" disabled>
                Pro Checkout Opening Soon
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
