$pp = [Runtime.InteropServices.Marshal]::GetActiveObject("PowerPoint.Application")
foreach ($p in @($pp.Presentations)) { if ($p.Name -eq "ThermOS_AI_Viva_12slides.pptx") { $p.Close(); "closed" } }
