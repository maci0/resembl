; ---- 100109BB ----
?_1935:
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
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
    nop
?_1936: mov eax, dword [esp+4H]
    xor ecx, ecx
    push ebx
    push ebp
    mov cl, byte [eax]
    push esi
    push edi
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea edx, [eax+eax*2]
    mov eax, dword [?_5668]
    add eax, ecx
    lea ebp, [eax+edx*4]
    mov al, byte [eax+edx*4]
    cmp al, 29
    jne ?_1940
    mov al, byte [ebp+247H]
    cmp al, 1
    jc ?_1940
    cmp al, 3
    ja ?_1940
    push ?_5335
    push 36
    call ?_0640
    mov esi, eax
    xor ebx, ebx
    add esp, 8
    cmp esi, ebx
    je ?_1940
    mov ecx, 9
    xor eax, eax
    mov edi, esi
    push ?_5334
    rep stosd
    mov ecx, dword [esp+18H]
    mov edx, dword [ecx+1H]
    xor ecx, ecx
    mov dword [esi], edx
    mov al, byte [ebp+247H]
    mov dword [esi+4H], eax
    mov cl, byte [ebp+247H]
    mov eax, dword [?_4927+ecx*4]
    lea edx, [eax+eax*4]
    shl edx, 2
    push edx
    call ?_0640
    mov edi, eax
    add esp, 8
    cmp edi, ebx
    mov dword [esi+1CH], edi
    jz ?_1937
    xor eax, eax
    push ?_5333
    mov al, byte [ebp+247H]
    mov eax, dword [?_4927+eax*4]
    lea ecx, [eax+eax*4]
    xor eax, eax
    shl ecx, 2
    mov edx, ecx
    shr ecx, 2
    rep stosd
    mov ecx, edx
    and ecx, 03H
    rep stosb
    xor eax, eax
    mov al, byte [ebp+247H]
    mov eax, dword [?_4928+eax*4]
    mov ecx, eax
    shl ecx, 4
    add ecx, eax
    shl ecx, 2
    push ecx
    call ?_0640
    mov edi, eax
    add esp, 8
    cmp edi, ebx
    mov dword [esi+20H], edi
    jnz ?_1941
?_1937: mov eax, dword [esi+1CH]
    cmp eax, ebx
    jz ?_1938
    push eax
    call ?_0663
    add esp, 4
    mov dword [esi+1CH], ebx
?_1938: mov eax, dword [esi+20H]
    cmp eax, ebx
    jz ?_1939
    push eax
    call ?_0663
    add esp, 4
    mov dword [esi+20H], ebx
?_1939: push esi
    call ?_0663
    add esp, 4
?_1940: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
