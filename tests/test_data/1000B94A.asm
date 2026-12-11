; ---- 1000B94A ----
?_1236:
    mov cl, byte [esi+8H]
    mov byte [ebp+166H], cl
    mov dl, byte [edi+8H]
    mov byte [eax+166H], dl
    mov ecx, dword [esi+4H]
    mov eax, dword [edi+4H]
    mov dword [edi+4H], ecx
    mov dword [esi+4H], eax
    mov eax, dword [esp+14H]
    mov edx, dword [ebx+6H]
    pop edi
    mov ecx, dword [eax+194H]
    pop esi
    sub ecx, edx
    pop ebp
    mov dword [eax+194H], ecx
    mov eax, 1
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
?_1237: push ebx
    push ebp
    mov ebp, dword [esp+0CH]
    push esi
    mov si, word [?_5629]
    xor ebx, ebx
    xor eax, eax
    mov ecx, ?_5705
?_1238: mov edx, dword [ebp+4H]
    cmp dword [ecx-10H], edx
    jnz ?_1239
    cmp si, 11
    mov dword [ecx-10H], -1
    seta dl
    add edx, 3
    mov dword [ecx], -1
    mov byte [ecx-4H], dl
    mov dword [ecx-8H], ebx
    or al, 01H
    jmp ?_1240
?_1239: cmp dword [ecx], edx
    jnz ?_1240
    mov dword [ecx], -1
    mov byte [ecx-4H], 1
?_1240: add ecx, 24
    cmp ecx, ?_5754
    jl ?_1238
    cmp byte [ebp+168H], bl
    jz ?_1243
    mov ecx, ?_5703
?_1241: mov dl, byte [ecx-4H]
    cmp dl, byte [ebp+168H]
    jnz ?_1242
    mov edx, dword [ecx]
    cmp edx, ebx
    jle ?_1242
    dec edx
    or al, 01H
    mov dword [ecx], edx
?_1242: add ecx, 24
    cmp ecx, ?_5752
    jl ?_1241
?_1243: mov byte [ebp+166H], bl
    mov byte [ebp+169H], bl
    mov byte [ebp+168H], bl
    pop esi
    pop ebp
    pop ebx
    ret
    nop
    nop
    nop
?_1244: mov dx, word [?_5629]
    push ebx
    push ebp
    mov ebp, dword [esp+0CH]
    push esi
    xor ebx, ebx
    xor esi, esi
    mov eax, ?_5705
?_1245: mov ecx, dword [ebp+4H]
    cmp dword [eax-10H], ecx
    jnz ?_1247
    cmp dword [esp+14H], ebx
    jz ?_1246
    mov ebp, dword [esp+10H]
    cmp dx, 11
    seta cl
    mov dword [eax-10H], -1
    add ecx, 3
    mov dword [eax], -1
    mov byte [eax-4H], cl
    mov dword [eax-8H], ebx
    or esi, 01H
    jmp ?_1248
?_1246: mov ebp, dword [esp+10H]
?_1247: cmp dword [eax], ecx
    jnz ?_1248
    mov dword [eax], -1
    mov byte [eax-4H], 1
?_1248: add eax, 24
    cmp eax, ?_5754
    jl ?_1245
    cmp byte [ebp+168H], bl
    jz ?_1251
    mov eax, ?_5703
?_1249: mov dl, byte [eax-4H]
    mov cl, byte [ebp+168H]
    cmp dl, cl
    jnz ?_1250
    mov ecx, dword [eax]
    cmp ecx, ebx
    jle ?_1250
    dec ecx
    or esi, 01H
    mov dword [eax], ecx
?_1250: add eax, 24
    cmp eax, ?_5752
    jl ?_1249
?_1251: cmp dword [esp+14H], ebx
    jz ?_1252
    mov byte [ebp+166H], bl
    mov byte [ebp+169H], bl
?_1252: mov byte [ebp+168H], bl
    pop esi
    pop ebp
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
?_1253: sub esp, 260
    xor eax, eax
    push ebx
    push ebp
    push esi
    push edi
    cmp dword [esp+11CH], 65617
    setl al
    dec eax
    and eax, 05H
    add eax, 37
    mov ebp, eax
    call ?_1158
    mov edi, dword [esp+118H]
    test edi, edi
    jnz ?_1254
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 260
    ret
