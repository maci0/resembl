; ---- 1001B542 ----
?_3297:
    call ?_3621
    mov ecx, dword [eax+14H]
    imul ecx, ecx, 214013
    add ecx, 2531011
    mov dword [eax+14H], ecx
    mov eax, ecx
    shr eax, 16
    and eax, 7FFFH
    ret
