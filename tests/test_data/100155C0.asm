; ---- 100155C0 ----
?_2373:
    mov ecx, dword [esp+4H]
    mov edx, dword [esp+10H]
    push esi
    mov eax, dword [ecx+0AH]
    lea esi, [edx+eax]
    mov eax, 2290649225
    imul esi
    add edx, esi
    sar edx, 5
    mov eax, edx
    shr eax, 31
    add edx, eax
    mov eax, dword [ecx+6H]
    add eax, edx
    mov dword [ecx+6H], eax
    mov eax, esi
    cdq
    mov esi, 60
    idiv esi
    mov eax, dword [esp+10H]
    mov dword [ecx+0AH], edx
    mov edx, dword [ecx+6H]
    lea esi, [edx+eax]
    mov eax, 2290649225
    imul esi
    add edx, esi
    sar edx, 5
    mov eax, edx
    shr eax, 31
    add edx, eax
    mov eax, esi
    add word [ecx+4H], dx
    mov esi, 60
    cdq
    idiv esi
    xor esi, esi
    mov si, word [ecx+4H]
    mov dword [ecx+6H], edx
    mov edx, dword [esp+0CH]
    add esi, edx
    cmp esi, 24
    jl ?_2375
    mov eax, 2863311531
    mul esi
    shr edx, 4
    lea eax, [edx*4]
    sub eax, edx
    neg eax
    lea esi, [esi+eax*8]
?_2374: mov eax, dword [ecx]
    inc eax
    dec edx
    mov dword [ecx], eax
    jnz ?_2374
?_2375: test esi, esi
    jge ?_2377
    mov edx, 23
    mov eax, 2863311531
    sub edx, esi
    mul edx
    shr edx, 4
    lea eax, [edx+edx*2]
    lea eax, [esi+eax*8]
?_2376: mov esi, dword [ecx]
    dec esi
    dec edx
    mov dword [ecx], esi
    jnz ?_2376
    mov word [ecx+4H], ax
    pop esi
    ret
