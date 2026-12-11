const LOGO_SRC = "https://s.cafebazaar.ir/images/icons/com.okala-eb0d0e61-7ec4-4b72-b625-388a6889041f_128x128.png";

export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="brand-lockup" aria-label="اُکالا">
      <img className="brand-logo" src={LOGO_SRC} alt="آیکون اُکالا" />
      {!compact && (
        <div>
          <div style={{ fontWeight: 800, lineHeight: 1.5 }}>اُکالا</div>
          <div className="brand-caption">سامانه ارزیابی استخدامی</div>
        </div>
      )}
    </div>
  );
}
