/** A person's photo, or their first initial on JB blue when they have not added one (Account and security). */
export default function Avatar({ user, size = 36, className = "" }) {
  const dim = { width: size, height: size, fontSize: Math.round(size * 0.42) };
  if (user?.photo) {
    return <img src={user.photo} alt="" style={dim} className={`shrink-0 rounded-full object-cover ${className}`} />;
  }
  return (
    <span aria-hidden style={dim} className={`grid shrink-0 place-items-center rounded-full bg-jb font-extrabold text-black ${className}`}>
      {(user?.name?.trim()?.[0] ?? "J").toUpperCase()}
    </span>
  );
}
