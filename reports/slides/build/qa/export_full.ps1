$src = "C:\Users\rohit\Downloads\GIS_Project\thermos-ai\reports\slides\ThermOS_AI_Presentation_15min.pptx"
$dst = "C:\Users\rohit\Downloads\GIS_Project\thermos-ai\reports\slides\build\qa\deck_full.pdf"
$pp = New-Object -ComObject PowerPoint.Application
$p = $pp.Presentations.Open($src, $true, $false, $false)
$p.SaveAs($dst, 32)
$p.Close()
$pp.Quit()
