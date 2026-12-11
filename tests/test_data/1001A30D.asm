; ---- 1001A30D ----
?_3043:
    push ebp
    mov ebp, esp
    sub esp, 12
    push ebx
    push esi
    push edi
    mov edi, dword [ebp+8H]
    xor ebx, ebx
    mov esi, dword [edi+10H]
    cmp dword [edi+4H], ebx
    mov dword [ebp-0CH], esi
    jge ?_3044
    mov dword [edi+4H], ebx
?_3044: push 1
    push ebx
    push esi
    call ?_3575
    add esp, 12
    cmp eax, ebx
    mov dword [ebp-4H], eax
    jl ?_3049
    mov ecx, dword [edi+0CH]
    test cx, 108H
    jnz ?_3045
    sub eax, dword [edi+4H]
    jmp ?_3062
?_3045: mov eax, dword [edi]
    mov edx, dword [edi+8H]
    mov ebx, eax
    sub ebx, edx
    test cl, 03H
    mov dword [ebp-8H], ebx
    jz ?_3048
    mov ebx, esi
    mov ecx, esi
    sar ebx, 5
    and ecx, 1FH
    mov ebx, dword [?_5809+ebx*4]
    lea ecx, [ecx+ecx*8]
    test byte [ebx+ecx*4+4H], 0FFFFFF80H
    jz ?_3050
    mov ecx, edx
?_3046: cmp ecx, eax
    jnc ?_3050
    cmp byte [ecx], 10
    jnz ?_3047
    inc dword [ebp-8H]
?_3047: inc ecx
    jmp ?_3046
?_3048: test cl, 0FFFFFF80H
    jnz ?_3050
    call ?_3107
    mov dword [eax], 22
?_3049: or eax, 0FFFFFFFFH
    jmp ?_3062
?_3050: cmp dword [ebp-4H], 0
    jnz ?_3051
    mov eax, dword [ebp-8H]
    jmp ?_3062
?_3051: test byte [edi+0CH], 01H
    je ?_3061
    mov ecx, dword [edi+4H]
    test ecx, ecx
    jnz ?_3052
    and dword [ebp-8H], ecx
    jmp ?_3061
?_3052: sub eax, edx
    add eax, ecx
    mov dword [ebp+8H], eax
    mov eax, esi
    sar eax, 5
    lea ebx, [?_5809+eax*4]
    mov eax, esi
    and eax, 1FH
    lea esi, [eax+eax*8]
    mov eax, dword [ebx]
    shl esi, 2
    test byte [esi+eax+4H], 0FFFFFF80H
    jz ?_3060
    push 2
    push 0
    push dword [ebp-0CH]
    call ?_3575
    add esp, 12
    cmp eax, dword [ebp-4H]
    jnz ?_3056
    mov eax, dword [edi+8H]
    mov ecx, dword [ebp+8H]
    add ecx, eax
?_3053: cmp eax, ecx
    jnc ?_3055
    cmp byte [eax], 10
    jnz ?_3054
    inc dword [ebp+8H]
?_3054: inc eax
    jmp ?_3053
?_3055: test byte [edi+0DH], 20H
    jmp ?_3059
?_3056: push 0
    push dword [ebp-4H]
    push dword [ebp-0CH]
    call ?_3575
    mov eax, 512
    add esp, 12
    cmp dword [ebp+8H], eax
    ja ?_3057
    mov ecx, dword [edi+0CH]
    test cl, 08H
    jz ?_3057
    test ch, 04H
    jz ?_3058
?_3057: mov eax, dword [edi+18H]
?_3058: mov dword [ebp+8H], eax
    mov eax, dword [ebx]
    test byte [esi+eax+4H], 04H
?_3059: jz ?_3060
    inc dword [ebp+8H]
?_3060: mov eax, dword [ebp+8H]
    sub dword [ebp-4H], eax
?_3061: mov eax, dword [ebp-8H]
    mov ecx, dword [ebp-4H]
    add eax, ecx
?_3062: pop edi
    pop esi
    pop ebx
    leave
    ret
