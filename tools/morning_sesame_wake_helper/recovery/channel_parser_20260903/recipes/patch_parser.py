from pathlib import Path
p=Path(r".\tools\morning_sesame_wake_helper\WakeAndPlayActivity.java")
s=p.read_text(encoding="utf-8")
old = '''    private static final Pattern VIDEO_BADGE = Pattern.compile(
            "thumbnailBadgeViewModel.*?text.:.([0-9:]+).*?"
                    + "animationActivationTargetId.:.([A-Za-z0-9_-]{11})",
            Pattern.DOTALL);'''
new = '''    private static final Pattern VIDEO_ENTRY = Pattern.compile(
            "\\\"videoWithContextRenderer\\\".*?\\\"lengthText\\\".*?"
                    + "\\\"text\\\":\\\"([0-9:]+)\\\".*?"
                    + "\\\"videoId\\\":\\\"([A-Za-z0-9_-]{11})\\\"",
            Pattern.DOTALL);'''
if old not in s:
    raise SystemExit("pattern marker missing")
s=s.replace(old,new)
s=s.replace('''        String html = fetch(CHANNEL_URL);
        Matcher matcher = VIDEO_BADGE.matcher(html);''',
'''        String html = decodeHexEscapes(fetch(CHANNEL_URL));
        Matcher matcher = VIDEO_ENTRY.matcher(html);''')
marker='''    private static int parseDuration(String text) {'''
helper='''    private static String decodeHexEscapes(String input) {
        StringBuilder output = new StringBuilder(input.length());
        for (int i = 0; i < input.length(); i++) {
            char current = input.charAt(i);
            if (current == '\\\\' && i + 3 < input.length()
                    && input.charAt(i + 1) == 'x') {
                int high = Character.digit(input.charAt(i + 2), 16);
                int low = Character.digit(input.charAt(i + 3), 16);
                if (high >= 0 && low >= 0) {
                    output.append((char) ((high << 4) | low));
                    i += 3;
                    continue;
                }
            }
            output.append(current);
        }
        return output.toString();
    }

'''
if marker not in s:
    raise SystemExit("parse marker missing")
s=s.replace(marker,helper+marker)
p.write_text(s,encoding="utf-8",newline="\n")
