$pp = [Runtime.InteropServices.Marshal]::GetActiveObject("PowerPoint.Application")
foreach ($p in @($pp.Presentations)) { if ($p.Name -eq "GIS_Presentation.pptx") { $p.Close(); "closed" } }
