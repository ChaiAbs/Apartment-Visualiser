import { useState } from "react";

/** An image that shows a small spinner in its place until it has loaded, then fades in. */
export function LoadingImg({ src, className, alt, onClick }: {
  src: string; className: string; alt: string; onClick?: () => void;
}) {
  const [loaded, setLoaded] = useState(false);
  return (
    <div className={`img-wrap ${className} ${loaded ? "loaded" : ""}`} onClick={onClick}>
      {!loaded && <span className="spinner small" />}
      <img src={src} alt={alt} onLoad={() => setLoaded(true)} onError={() => setLoaded(true)} />
    </div>
  );
}
