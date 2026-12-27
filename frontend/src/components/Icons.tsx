/** The mark: a monarch whose wings are the two directions a price can go. */
export function Mark() {
  return (
    <svg viewBox="0 0 24 21" aria-hidden="true">
      <g>
        <path fill="#f0924f" d="M11.4 11.5C9.6 5.2 5.2 1 .9 1.4.4 7.2 4 12.400 11.4 11.500Z" />
        <path fill="#c24a08" d="M11.4 12.800C6.800 12.600 3.400 14.300 4 18.100 7.200 21.200 11 18 11.400 12.800Z" />
        <path fill="#6aabf1" d="M12.600 11.500C14.400 5.200 18.800 1 23.100 1.400 23.600 7.200 20 12.400 12.600 11.500Z" />
        <path fill="#2f7ddb" d="M12.600 12.800C17.200 12.600 20.600 14.300 20 18.100 16.800 21.200 13 18 12.600 12.800Z" />
      </g>
    </svg>
  );
}

const PATHS = {
  market: "M3 3h8v11H3zM14 3h7v6h-7zM14 12h7v9h-7zM3 17h8v4H3z",
  watchlist: "M2 12c3-5 6-7 10-7s7 2 10 7c-3 5-6 7-10 7s-7-2-10-7zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
  unseen: "M2 12c3-5 6-7 10-7s7 2 10 7c-3 5-6 7-10 7s-7-2-10-7zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM4 20 20 4",
  portfolio: "M12 3a9 9 0 1 0 9 9h-9zM16 3.500A9 9 0 0 1 20.500 8H16z",
  changes: "M5 3h10l4 4v14H5zM8.500 11h7M8.500 15h4",
  compare: "M5 20V10M10 20V4M15 20v-7M20 20V8",
  settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5zM9 14.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5z",
  guide: "M12 6c-2-1.500-5-2-9-2v14c4 0 7 .5 9 2 2-1.500 5-2 9-2V4c-4 0-7 .5-9 2zM12 6v14",
  fold: "M4 4h16v16H4zM9.500 4v16M16 9.500 13.500 12l2.500 2.500",
  search: "M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13zM15.500 15.500 20 20",
  light: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.400 1.400M17.600 17.600 19 19M5 19l1.400-1.400M17.600 6.400 19 5",
  dark: "M20 14.500A8.500 8.500 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500z",
  get: "M12 4v10M7.5 10l4.5 4.5L16.5 10M4 19.500h16",
  bell: "M6 16.500V11a6 6 0 0 1 12 0v5.500l1.500 2h-15zM10 21h4",
  test: "M3 19c4 0 4-10 8-10s3 5 10-5M16 4h5v5",
};

export function Icon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
