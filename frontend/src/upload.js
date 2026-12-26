export function validateUpload(file) {
 if (!file) return 'Choose a CSV or XLSX dataset.'
 if (!/\.(csv|xlsx)$/i.test(file.name)) return 'This file type is unsupported. Export your spreadsheet as CSV or XLSX and try again.'
 if (file.size === 0) return 'This file is empty. Choose a dataset containing rows.'
 if (file.size > 20_000_000) return 'This file exceeds the 20 MB upload limit.'
 return ''
}
