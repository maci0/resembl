; ---- 10011790 ----
?_2018:
    push esi
    push edi
    mov edi, dword [esp+0CH]
    lea ecx, [esp+0CH]
    mov eax, dword [edi+8H]
    push eax
    push 0
    push 0
    push ecx
    call ?_2425
    mov edx, dword [esp+1CH]
    add esp, 16
    test edx, edx
    je ?_2024
    mov ax, word [edx+27H]
    cmp ax, 65535
    je ?_2024
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    lea ecx, [?_5632+eax*4]
    mov eax, dword [?_5547]
    cmp ecx, eax
    je ?_2024
    xor ecx, ecx
    mov esi, dword [?_5668]
    mov cl, byte [edx]
    add esi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [esi+eax*4], 29
    jz ?_2019
    pop edi
    mov eax, 4294967294
    pop esi
    ret
?_2019: mov esi, dword [edx+65H]
    test esi, esi
    jnz ?_2020
    pop edi
    mov eax, 4294967293
    pop esi
    ret
?_2020: mov ecx, dword [edi+0CH]
    push ecx
    push esi
    call ?_1891
    add esp, 8
    test eax, eax
    jnz ?_2021
    pop edi
    mov eax, 4294967292
    pop esi
    ret
?_2021: mov dl, byte [edi+10H]
    mov eax, dword [edi+0CH]
    push edx
    push eax
    push esi
    call ?_1900
    add esp, 12
    test eax, eax
    jnz ?_2022
    pop edi
    mov eax, 4294967289
    pop esi
    ret
?_2022: xor ecx, ecx
    mov cl, byte [eax+0CH]
    mov edx, ecx
    mov ecx, dword [edi+13H]
    add ecx, edx
    xor edx, edx
    test ecx, ecx
    setle dl
    dec edx
    and ecx, edx
    cmp ecx, 255
    jl ?_2023
    mov ecx, 255
?_2023: mov byte [eax+0CH], cl
    pop edi
    xor eax, eax
    pop esi
    ret
