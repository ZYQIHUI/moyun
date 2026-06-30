/**
 * File upload composable for chat attachments.
 *
 * Manages allowed file types, validation, and attachment state.
 * To add new file types, update ALLOWED_EXTENSIONS and ALLOWED_MIME_TYPES below.
 */
import { ref } from 'vue'

// ---- Configuration: add new types here ----
const ALLOWED_EXTENSIONS = new Set([
  // images
  '.png', '.jpg', '.jpeg', '.bmp', '.tiff',
  // text
  '.txt', '.csv', '.md', '.json',
  // binary/mixed
  '.pdf', '.docx', '.doc', '.pptx', '.ppt', '.xlsx', '.xls',
])

const ALLOWED_MIME_TYPES = new Set([
  // images
  'image/png', 'image/jpeg', 'image/bmp', 'image/tiff',
  // text
  'text/plain', 'text/csv', 'text/markdown', 'application/json',
  // binary/mixed
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'application/msword',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  'application/vnd.ms-excel',
])
// -------------------------------------------

export function useFileUpload() {
  const attachedFiles = ref([])
  const fileInputRef = ref(null)
  const uploadError = ref('')

  function triggerSelect() {
    fileInputRef.value?.click()
  }

  function validateFile(file) {
    const ext = '.' + file.name.split('.').pop().toLowerCase()
    if (!ALLOWED_EXTENSIONS.has(ext)) {
      return `不支持的文件类型: ${ext}`
    }
    // MIME secondary check (guards against extension spoofing)
    if (file.type && !ALLOWED_MIME_TYPES.has(file.type)) {
      return `文件类型不匹配: ${file.name}`
    }
    return null
  }

  function onFileSelected(e) {
    const files = Array.from(e.target?.files || [])
    if (!files.length) return
    uploadError.value = ''
    const rejected = []
    for (const file of files) {
      const err = validateFile(file)
      if (err) {
        rejected.push(`${file.name} (${err})`)
        continue
      }
      attachedFiles.value.push({
        name: file.name,
        size: file.size,
        type: file.type,
        file, // keep File object for future upload API
      })
    }
    if (rejected.length) {
      uploadError.value = rejected.join('\n')
    }
    // Reset input so the same file can be selected again
    if (fileInputRef.value) fileInputRef.value.value = ''
  }

  function removeFile(index) {
    attachedFiles.value.splice(index, 1)
  }

  function clearFiles() {
    attachedFiles.value = []
    uploadError.value = ''
  }

  function formatFileSize(bytes) {
    if (bytes < 1024) return bytes + ' B'
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
  }

  /**
   * Read all attached files as base64 strings.
   * Returns a Promise that resolves to an array of { name, base64, size }.
   */
  async function readFilesAsBase64() {
    const results = []
    for (const att of attachedFiles.value) {
      try {
        const base64 = await new Promise((resolve, reject) => {
          const reader = new FileReader()
          reader.onload = () => {
            // data URL format: data:<mime>;base64,<data>
            const dataUrl = reader.result
            const base64Part = dataUrl.split(',')[1] || ''
            resolve(base64Part)
          }
          reader.onerror = () => reject(reader.error)
          reader.readAsDataURL(att.file)
        })
        results.push({ name: att.name, base64, size: att.size })
      } catch {
        // Skip files that fail to read
      }
    }
    return results
  }

  return {
    attachedFiles,
    fileInputRef,
    uploadError,
    triggerSelect,
    onFileSelected,
    removeFile,
    clearFiles,
    formatFileSize,
    readFilesAsBase64,
  }
}
