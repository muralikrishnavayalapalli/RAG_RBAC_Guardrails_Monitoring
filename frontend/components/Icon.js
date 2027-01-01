const PATHS = {
  send: "M12 19V5M5 12l7-7 7 7",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
  check: "m5 13 4 4L19 7",
  close: "M6 6l12 12M18 6 6 18",
  menu: "M4 7h16M4 12h16M4 17h16",
  plus: "M12 5v14M5 12h14",
  up: "M7 11v9H4v-9zM7 11l4-8c1.700 0 3 1.300 3 3v3h5.500a1.500 1.500 0 0 1 1.500 1.800l-1.400 7A1.500 1.500 0 0 1 18.100 20H7",
  down: "M17 13V4h3v9zM17 13l-4 8c-1.700 0-3-1.300-3-3v-3H4.500A1.500 1.500 0 0 1 3 13.200l1.400-7A1.500 1.500 0 0 1 5.900 4H17",
  retry: "M20 11a8 8 0 1 0-2.300 6.300M20 5v6h-6",
  file: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
  lock: "M6 11h12v9H6zM9 11V7a3 3 0 0 1 6 0v4",
  turn: "M6 5v6a3 3 0 0 0 3 3h10M15 10l4 4-4 4",
};

export default function Icon({ name, size = 18, className = "" }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 ${className}`} aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
