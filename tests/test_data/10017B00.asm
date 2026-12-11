; ---- 10017B00 ----
?_2713:
    push ebp
    push edi
    mov edi, dword [esp+0CH]
    xor ecx, ecx
    mov edx, dword [?_5668]
    mov cl, byte [edi]
    add edx, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    mov ecx, dword [esp+14H]
    cmp ecx, 65535
    lea eax, [eax+eax*2]
    lea ebp, [edx+eax*4]
    mov ax, word [esp+10H]
    mov word [edi+25H], ax
    je ?_2722
    mov ax, word [edi+27H]
    push ebx
    xor ebx, ebx
    cmp ax, 65535
    push esi
    jz ?_2714
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*8]
    lea eax, [eax+eax*4]
    cmp dword [?_5649+eax*4], edi
    jnz ?_2714
    mov dword [?_5649+eax*4], ebx
?_2714: mov word [edi+27H], cx
    mov al, byte [ebp]
    cmp al, 2
    jnz ?_2716
    mov eax, ecx
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*8]
    lea edx, [eax+eax*4]
    mov eax, dword [?_5649+edx*4]
    cmp eax, ebx
    jz ?_2715
    mov al, byte [eax]
    cmp al, byte [edi]
    ja ?_2716
?_2715: mov dword [?_5649+edx*4], edi
?_2716: lea eax, [ecx+ecx*2]
    lea eax, [eax+eax*8]
    lea esi, [eax+eax*4]
    shl esi, 2
    mov al, byte [?_5633+esi]
    cmp al, 6
    jz ?_2717
    cmp al, 7
    jnz ?_2719
?_2717: push edi
    call ?_2973
    add esp, 4
    cmp eax, ebx
    jz ?_2719
    mov ecx, dword [eax+1B4H]
    mov byte [eax+165H], bl
    and ecx, 0FFFFFFFEH
    mov dword [eax+1B4H], ecx
    mov cl, byte [ebp]
    cmp cl, 5
    jz ?_2718
    cmp cl, 9
    jnz ?_2719
?_2718: mov dword [eax+16CH], ebx
?_2719: mov ecx, dword [?_5669]
    mov edx, 20488
?_2720: mov ax, word [ecx]
    test ax, ax
    jz ?_2721
    mov ebp, dword [?_5693]
    and eax, 0FFFFH
    mov ebx, eax
    shl ebx, 6
    add ebp, ebx
    cmp byte [eax+ebp], 29
    jnz ?_2721
    mov eax, dword [ecx+1CH]
    mov ebx, dword [edi+1H]
    cmp eax, ebx
    jnz ?_2721
    mov eax, dword [?_5634+esi]
    mov dword [ecx+0AH], eax
    mov eax, dword [ecx+14H]
    test eax, eax
    jz ?_2721
    mov ebx, dword [?_5634+esi]
    mov dword [eax+0AH], ebx
?_2721: add ecx, 67
    dec edx
    jnz ?_2720
    pop esi
    pop ebx
?_2722: pop edi
    pop ebp
    ret
