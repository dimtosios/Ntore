on run
    set rootDir to (POSIX path of (path to home folder)) & "Library/Application Support/EchoSales/"
    set scriptFile to quoted form of (rootDir & "current/launch.sh")
    set logFile to quoted form of (rootDir & "startup.log")
    try
        do shell script "umask 077; /usr/bin/nohup /bin/bash " & scriptFile & " >>" & logFile & " 2>&1 </dev/null &"
    on error msg
        display dialog msg with title "Echo Sales" buttons {"OK"}
    end try
end run
