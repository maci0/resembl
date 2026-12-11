; ---- 10017F30 ----
?_2752:
    mov ecx, dword [esp+4H]
    mov eax, dword [esp+8H]
    add ecx, 93
    push eax
    push ecx
    call ?_2502
    sub eax, -2
    add esp, 8
    neg eax
    sbb eax, eax
    and eax, 03H
    add eax, -3
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
