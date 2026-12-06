import Foundation

public enum WorkFolders {
    /// A repack folder's name without its trailing "[... Repack]" tag (the same rule as gamemaster/cleanup.py).
    public static func friendlyName(_ name: String) -> String {
        guard let regex = try? NSRegularExpression(pattern: #"\s*\[[^\]]*repack[^\]]*\]\s*$"#, options: .caseInsensitive) else { return name }
        let range = NSRange(name.startIndex..., in: name)
        let cleaned = regex.stringByReplacingMatches(in: name, range: range, withTemplate: "").trimmingCharacters(in: .whitespaces)
        return cleaned.isEmpty ? name : cleaned
    }

    /// The CLI's work-folder name for a game: the same rule as gamemaster/cleanup.py `work_dir_for`
    /// (runs of anything but ASCII letters, digits, dot, underscore and dash become one dash; dashes at the ends go).
    public static func slug(_ name: String) -> String {
        var out = ""
        var pendingDash = false
        for scalar in name.unicodeScalars {
            let valid = scalar.value < 128 && (CharacterSet.alphanumerics.contains(scalar) || "._-".unicodeScalars.contains(scalar))
            if valid {
                if pendingDash && !out.isEmpty { out.append("-") }
                pendingDash = false
                out.unicodeScalars.append(scalar)
            } else {
                pendingDash = true
            }
        }
        let trimmed = out.trimmingCharacters(in: CharacterSet(charactersIn: "-"))
        return trimmed.isEmpty ? "game" : trimmed
    }
}
