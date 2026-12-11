; ---- 1000BD28 ----
?_1264:
    push 1
    push ?_5237
    push 3719
    push ?_5244
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 260
    ret
    nop
    nop
?_1265: mov ecx, dword [esp+4H]
    mov al, byte [ecx+2H]
    cmp al, 1
    jz ?_1266
    cmp al, 2
    jnz ?_1267
?_1266: mov al, byte [ecx+164H]
    test al, al
    jz ?_1267
    lea eax, [ecx+1B4H]
    push esi
    mov esi, eax
    xor edx, edx
    mov dword [esi], edx
    mov dword [esi+4H], edx
    mov dword [esi+8H], edx
    mov dword [esi+0CH], edx
    mov dword [ecx+1C0H], -1
    mov ecx, dword [eax]
    pop esi
    or ecx, 01H
    mov dword [eax], ecx
?_1267: ret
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
    nop
?_1268: mov eax, dword [esp+4H]
    test byte [eax+1CCH], 04H
    jz ?_1269
    mov edx, dword [eax+16CH]
    test edx, edx
    jz ?_1269
    xor ecx, ecx
    push esi
    mov cl, byte [edx]
    mov esi, dword [?_5668]
    add esi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    mov cl, byte [esi+eax*4]
    pop esi
    cmp cl, 30
    jnz ?_1269
    mov ecx, dword [edx+65H]
    xor eax, eax
    test ecx, ecx
    setne al
    ret
