help([[Sets up environment to use the OLCF Test Harness]])
whatis("Name: OLCF Test Harness")
whatis("Description: Sets up environment to use the OLCF Test Harness")

local module_file = myFileName()
local harness_dir = module_file:match("^(.*)/modulefiles/[^/]+$")

setenv("OLCF_HARNESS_DIR", harness_dir)
prepend_path("PATH", pathJoin(harness_dir, "bin"))
