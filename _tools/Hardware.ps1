$ErrorActionPreference = 'Stop'
$sys = Get-CimInstance Win32_ComputerSystem
$os = Get-CimInstance Win32_OperatingSystem
$bios = Get-CimInstance Win32_BIOS
$board = Get-CimInstance Win32_BaseBoard
$machine = "$($sys.Manufacturer) $($sys.Model) $($bios.Manufacturer) $($board.Product)"
# HypervisorPresent is also true on a physical machine running Hyper-V.
$virtual = $machine -match 'virtual|vmware|vbox|qemu|kvm|bochs|xen|parallels|bhyve|seabios|amazon ec2|google compute|openstack|hyper-v|standard pc|hvm|nutanix|ovirt|red hat|edk ii'
@{
    virtual = ($virtual -or (Test-Path 'HKLM:\SOFTWARE\Microsoft\Virtual Machine\Guest\Parameters'))
    identified = [bool]($sys.Manufacturer -and $sys.Model -and $bios.Manufacturer)
    build = [int]$os.BuildNumber
    cpus = [int]$sys.NumberOfLogicalProcessors
    total_mib = [int]($sys.TotalPhysicalMemory / 1MB)
    free_mib = [int]($os.FreePhysicalMemory / 1KB)
} | ConvertTo-Json -Compress
