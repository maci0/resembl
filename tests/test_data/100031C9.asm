; ---- 100031C9 ----
?_0237:
    xor al, al
    add esp, 28
    ret
    nop
?_0238:
    dd ?_0234
    dd ?_0236
    dd ?_0237
?_0239: db 00H, 02H, 00H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 01H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 01H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 01H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 01H, 90H
    db 90H, 90H, 90H, 90H
?_0240: mov ecx, dword [esp+10H]
    mov edx, dword [esp+8H]
    mov eax, dword [esp+4H]
    cmp edx, 5
    push ebx
    mov dword [ecx], 0
    jl ?_0241
    cmp byte [eax-5H], -24
    jnz ?_0241
    mov eax, dword [eax-4H]
    mov edx, dword [esp+10H]
    add eax, edx
    pop ebx
    mov dword [ecx], eax
    mov al, 1
    ret
