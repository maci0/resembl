; ---- 1000C402 ----
?_1306:
    fstp st0
    fld dword [?_4910]
    mov eax, 1
    fstp dword [ecx+4H]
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
?_1307: push ebx
    push esi
    mov esi, dword [esp+10H]
    push edi
    mov eax, dword [esi]
    push eax
    call ?_2817
    mov ebx, eax
    xor edi, edi
    add esp, 4
    cmp ebx, edi
    je ?_1311
    mov ecx, dword [esp+18H]
    push ebp
    push 255
    push edi
    mov edx, dword [ecx+5DH]
    push 6
    push 2
    push edx
    call ?_2482
    add esp, 20
    mov dword [ebx+170H], edi
    mov dword [ebx+16CH], edi
    mov ebp, eax
    add esi, 12
    mov edi, 6
?_1308: mov eax, dword [esi]
    test eax, eax
    jz ?_1310
    test ebp, ebp
    jz ?_1309
    push eax
    lea eax, [ebp+14H]
    push eax
    call ?_2502
    add esp, 8
?_1309: mov dword [esi], 0
    mov dword [esi+4H], 0
?_1310: add esi, 8
    dec edi
    jnz ?_1308
    mov edi, dword [esp+18H]
    mov ecx, 15
    xor eax, eax
    push 1
    rep stosd
    xor ecx, ecx
    mov cx, word [ebx]
    push ecx
    call ?_2757
    add esp, 8
    mov eax, 1
    pop ebp
    pop edi
    pop esi
    pop ebx
    ret
