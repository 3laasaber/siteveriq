const file = document.querySelector('#file')
file?.addEventListener('change', async () => {
  if (file.files[0]) document.querySelector('#rows').value = await file.files[0].text()
})
