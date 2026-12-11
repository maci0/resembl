; ---- 10004B80 ----
?_0431:
    mov eax, dword [esp+14H]
    push 28
    push 1
    mov ecx, dword [eax+28H]
    push ecx
    call near [eax+20H]
    add esp, 12
    test eax, eax
    jz ?_0432
    mov dl, byte [esp+4H]
    mov cl, byte [esp+8H]
    mov byte [eax+10H], dl
    mov edx, dword [esp+0CH]
    mov byte [eax+11H], cl
    mov ecx, dword [esp+10H]
    mov dword [eax], 0
    mov dword [eax+14H], edx
    mov dword [eax+18H], ecx
?_0432: ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
