; ---- 100077C0 ----
?_0768:
    sub esp, 28
    mov eax, dword [esp+24H]
    push ebx
    push ebp
    push esi
    mov ebx, dword [eax]
    mov ecx, dword [eax+4H]
    mov eax, dword [eax+8H]
    mov dword [esp+18H], ecx
    push edi
    xor esi, esi
    mov edx, dword [eax]
    mov ecx, dword [eax+4H]
    mov ebp, dword [eax+10H]
    mov dword [esp+14H], edx
    mov edx, dword [eax+8H]
    mov dword [esp+24H], ecx
    mov dword [esp+20H], edx
    mov edx, dword [esp+30H]
    mov ecx, 8
    xor eax, eax
    lea edi, [edx+0B34H]
    mov dword [esp+10H], esi
    rep stosd
    mov eax, dword [edx+144CH]
    mov dword [esp+28H], ebp
    mov ecx, dword [edx+eax*4+0B54H]
    mov word [ebx+ecx*4+2H], si
    mov esi, dword [edx+144CH]
    inc esi
    cmp esi, 573
    jge ?_0782
    lea eax, [edx+esi*4+0B54H]
    mov dword [esp+30H], eax
    mov eax, 573
    sub eax, esi
    add esi, eax
    mov dword [esp+18H], eax
    mov dword [esp+34H], esi
?_0769: mov ecx, dword [esp+30H]
    xor eax, eax
    xor edi, edi
    mov ecx, dword [ecx]
    mov ax, word [ebx+ecx*4+2H]
    mov di, word [ebx+eax*4+2H]
    mov eax, edi
    inc eax
    cmp eax, ebp
    jle ?_0770
    mov edi, dword [esp+10H]
    mov eax, ebp
    inc edi
    mov dword [esp+10H], edi
?_0770: mov edi, dword [esp+1CH]
    mov word [ebx+ecx*4+2H], ax
    cmp ecx, edi
    jg ?_0773
    mov esi, dword [esp+20H]
    inc word [edx+eax*2+0B34H]
    xor edi, edi
    cmp ecx, esi
    jl ?_0771
    mov edi, ecx
    sub edi, esi
    mov esi, dword [esp+24H]
    mov edi, dword [esi+edi*4]
?_0771: mov si, word [ebx+ecx*4]
    add eax, edi
    and esi, 0FFFFH
    imul eax, esi
    add dword [edx+16A0H], eax
    mov eax, dword [esp+14H]
    test eax, eax
    jz ?_0772
    mov ebp, dword [esp+14H]
    xor eax, eax
    mov ax, word [ebp+ecx*4+2H]
    mov ecx, dword [edx+16A4H]
    add eax, edi
    mov ebp, dword [esp+28H]
    imul eax, esi
    add ecx, eax
    mov dword [edx+16A4H], ecx
?_0772: mov esi, dword [esp+34H]
?_0773: mov ecx, dword [esp+30H]
    mov eax, dword [esp+18H]
    add ecx, 4
    dec eax
    mov dword [esp+30H], ecx
    mov dword [esp+18H], eax
    jne ?_0769
    mov edi, dword [esp+10H]
    test edi, edi
    je ?_0782
?_0774: lea eax, [ebp-1H]
    cmp word [edx+eax*2+0B34H], 0
    lea ecx, [edx+eax*2+0B34H]
    jnz ?_0776
?_0775: sub ecx, 2
    dec eax
    cmp word [ecx], 0
    jz ?_0775
?_0776: dec word [edx+eax*2+0B34H]
    add word [edx+eax*2+0B36H], 2
    dec word [edx+ebp*2+0B34H]
    sub edi, 2
    test edi, edi
    jg ?_0774
    test ebp, ebp
    mov edi, ebp
    je ?_0782
    lea ebp, [edx+ebp*2+0B34H]
    mov dword [esp+18H], ebp
?_0777: xor eax, eax
    mov ax, word [ebp]
    test eax, eax
    mov dword [esp+30H], eax
    jz ?_0781
    lea ebp, [edx+esi*4+0B54H]
?_0778: mov esi, dword [esp+34H]
    mov ecx, dword [ebp-4H]
    dec esi
    sub ebp, 4
    mov dword [esp+34H], esi
    mov esi, dword [esp+1CH]
    cmp ecx, esi
    mov dword [esp+28H], ebp
    jg ?_0780
    lea esi, [ebx+ecx*4+2H]
    xor eax, eax
    mov ax, word [esi]
    cmp eax, edi
    jz ?_0779
    mov ebp, edi
    sub ebp, eax
    xor eax, eax
    mov ax, word [ebx+ecx*4]
    imul ebp, eax
    mov eax, dword [edx+16A0H]
    add eax, ebp
    mov ebp, dword [esp+28H]
    mov dword [edx+16A0H], eax
    mov word [esi], di
?_0779: mov eax, dword [esp+30H]
    dec eax
    mov dword [esp+30H], eax
?_0780: test eax, eax
    jnz ?_0778
    mov esi, dword [esp+34H]
?_0781: mov ebp, dword [esp+18H]
    dec edi
    sub ebp, 2
    test edi, edi
    mov dword [esp+18H], ebp
    jnz ?_0777
?_0782: pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 28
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
    nop
